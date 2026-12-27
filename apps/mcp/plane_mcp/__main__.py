# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Main entry point for the Plane MCP Server."""

import json
import logging
import os
import sys
from datetime import UTC, datetime
from enum import Enum

import uvicorn
from fastmcp.server.dependencies import get_access_token
from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.routing import Mount

from plane_mcp.auth import RefuseWhatIsNotACredentialError, is_workspace_slug
from plane_mcp.config import plane_base_url
from plane_mcp.middleware import error_summary
from plane_mcp.server import LOG_PAYLOADS, get_header_mcp, get_stdio_mcp

HTTP_PORT = 8211

# How long a stopping server waits for calls already running. A call to Plane times
# out at 30 seconds, so this lets one finish and answer. The container's stop grace
# period has to be longer, or the runtime kills the server first.
GRACEFUL_SHUTDOWN_SECONDS = 35


class WithholdValues(logging.Filter):
    """Keep record values out of the log unless LOG_PAYLOADS asks for them.

    A validation error quotes the values it choked on, and those are work item
    content. The count and what failed are enough to see that it happened. Any
    other error is logged as its kind, and its HTTP status when Plane answered.
    """

    MARKERS = ("validation error", "Invalid arguments for tool")
    NOTE = " (values withheld; set LOG_PAYLOADS=true to log them)"

    def _summary(self, text: str) -> str:
        first_line = text.split("\n", 1)[0].split(": [", 1)[0]
        return first_line + self.NOTE

    def filter(self, record: logging.LogRecord) -> bool:
        if LOG_PAYLOADS:
            return True
        message = record.getMessage()
        if any(marker in message for marker in self.MARKERS):
            try:
                parsed = json.loads(message)
            except (ValueError, TypeError):
                parsed = None
            if isinstance(parsed, dict) and isinstance(parsed.get("error"), str):
                parsed["error"] = self._summary(parsed["error"])
                record.msg = json.dumps(parsed)
            else:
                record.msg = self._summary(message)
            record.args = None
        error = record.exc_info[1] if record.exc_info else None
        if error is not None:
            record.exc_info = None
            if any(marker in str(error) for marker in self.MARKERS):
                record.withheld_error = (self._summary(str(error)), type(error).__name__)
            else:
                # Any other error: what Plane answered, or what a tool raised, quotes values too.
                record.withheld_error = error_summary(error)
        return True


class WorkspaceContextFilter(logging.Filter):
    """Attach the workspace a request is bound to, to every log record.

    Pulls the current request's access token via FastMCP's dependency, which
    returns None (never raises) outside a request context -- so startup logs
    and stdio mode fall back to the configured workspace.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        workspace_slug = None
        try:
            token = get_access_token()
            if token:
                workspace_slug = token.claims.get("workspace_slug")
        except Exception as exc:
            # Never let logging enrichment break a request, but leave a signal.
            record.workspace_context_enrichment_error = type(exc).__name__
        record.workspace_slug = workspace_slug or os.getenv("PLANE_WORKSPACE_SLUG") or None
        return True


class JSONFormatter(logging.Formatter):
    """JSON log formatter for structured logging (Datadog, ELK, etc.)."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
        }
        # The logging middleware emits a JSON object as its log message. Promote
        # those keys to top-level fields (event, method, tool, duration_ms, ...)
        raw_message = record.getMessage()
        try:
            parsed = json.loads(raw_message)
        except (ValueError, TypeError):
            parsed = None
        if isinstance(parsed, dict):
            log_entry.update(parsed)
        else:
            log_entry["message"] = raw_message
        workspace_slug = getattr(record, "workspace_slug", None)
        if workspace_slug:
            log_entry["workspace_slug"] = workspace_slug
        err = getattr(record, "workspace_context_enrichment_error", None)
        if err:
            log_entry["workspace_context_enrichment_error"] = err
        if record.exc_info and record.exc_info[1]:
            log_entry["error"] = str(record.exc_info[1])
            log_entry["error_type"] = type(record.exc_info[1]).__name__
        withheld = getattr(record, "withheld_error", None)
        if withheld:
            log_entry["error"], log_entry["error_type"] = withheld
        return json.dumps(log_entry)


def _json_handler() -> logging.Handler:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JSONFormatter())
    handler.addFilter(WorkspaceContextFilter())
    handler.addFilter(WithholdValues())
    return handler


def configure_json_logging(*names: str) -> None:
    """Replace the named loggers' handlers with one JSON handler on stderr.

    stderr, never stdout: in stdio mode stdout is the protocol channel.
    """
    for name in names:
        target = logging.getLogger(name)
        for handler in target.handlers[:]:
            target.removeHandler(handler)
        target.addHandler(_json_handler())
        target.setLevel(logging.INFO)
        target.propagate = False


configure_json_logging("fastmcp")

logger = logging.getLogger("fastmcp.plane_mcp")


class ServerMode(Enum):
    STDIO = "stdio"
    HTTP = "http"


def api_key_path(prefix: str = "") -> str:
    """Where the API-key app is mounted. The MCP endpoint itself is this + /mcp."""
    return prefix.rstrip("/") + "/http/api-key"


def build_http_app(prefix: str = "") -> Starlette:
    """The streamable-HTTP app: one MCP endpoint, authenticated by a Plane API key."""
    header_mcp = get_header_mcp()
    # A plain JSON answer per request, not an event stream. No tool here streams
    # anything, and an event stream is closed the moment the server is told to stop,
    # which would cut off a call that is still running: the caller could not tell
    # whether its write happened. A JSON answer is held open until the call is done.
    header_app = header_mcp.http_app(stateless_http=True, json_response=True)

    app = Starlette(
        routes=[Mount(api_key_path(prefix), app=RefuseWhatIsNotACredentialError(header_app, header_mcp.auth))],
        lifespan=header_app.lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    return app


def main() -> None:
    """Run the MCP server."""
    try:
        server_mode = ServerMode(sys.argv[1]) if len(sys.argv) > 1 else ServerMode.STDIO
    except ValueError:
        modes = ", ".join(mode.value for mode in ServerMode)
        raise SystemExit(f"Unknown mode {sys.argv[1]!r}. Use one of: {modes}.") from None

    # Fail at startup, not on the first tool call, when the instance is not configured.
    plane_base_url()

    if server_mode == ServerMode.STDIO:
        if not os.getenv("PLANE_API_KEY"):
            raise ValueError("PLANE_API_KEY is not set")
        if not os.getenv("PLANE_WORKSPACE_SLUG"):
            raise ValueError("PLANE_WORKSPACE_SLUG is not set")
        if not is_workspace_slug(os.environ["PLANE_WORKSPACE_SLUG"]):
            raise ValueError("PLANE_WORKSPACE_SLUG is not a workspace slug")

        # stdout is the protocol; the banner would only add noise, and an update check, to the client's log.
        get_stdio_mcp().run(show_banner=False)
        return

    prefix = os.getenv("MCP_PATH_PREFIX") or ""
    app = build_http_app(prefix)
    configure_json_logging("uvicorn", "uvicorn.error")

    logger.info("Starting HTTP server at %s/mcp", api_key_path(prefix))
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=HTTP_PORT,
        log_level="info",
        # None, or uvicorn installs its own handlers over the JSON ones set above: its
        # startup lines and any traceback would then be plain text that skips the filters.
        log_config=None,
        access_log=False,
        timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_SECONDS,
    )


if __name__ == "__main__":
    main()
