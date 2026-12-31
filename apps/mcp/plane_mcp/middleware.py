# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Custom FastMCP middleware for the Plane MCP Server."""

from __future__ import annotations

import re
from collections.abc import Collection
from typing import Any

import requests
from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware, MiddlewareContext
from fastmcp.server.middleware.logging import StructuredLoggingMiddleware
from fastmcp.utilities.logging import get_logger

from plane_mcp.client import HttpError
from plane_mcp.coercion import coerce_arguments
from plane_mcp.config import ConfigurationError, plane_base_url
from plane_mcp.tools import refusal_result
from plane_mcp.tools.registry import action_arguments

logger = get_logger(__name__)

# Logged in place of a tool or action name the server does not have. The name is
# whatever the caller sent, so it is not recorded as it came.
UNKNOWN = "(unknown)"


WITHHELD = "(text withheld; set LOG_PAYLOADS=true to log it)"


def error_summary(error: BaseException) -> tuple[str, str]:
    """What the log may say about `error` when payloads are off, and the kind of error it is.

    An error's text repeats what it choked on: Plane's answer quotes the values
    it was sent, and a refusal quotes the argument. Those are record content, so
    what is logged is the HTTP status when Plane answered, and the kind of error
    otherwise.
    """
    cause = error.__cause__ if isinstance(error, ToolError) and error.__cause__ is not None else error
    kind = type(cause).__name__
    if isinstance(cause, HttpError):
        return f"HTTP {cause.status_code} from Plane {WITHHELD}", kind
    if isinstance(cause, ConfigurationError):
        # Written by this server about its own settings.
        return str(cause), kind
    return f"{kind} {WITHHELD}", kind


def missing_action_error(tool: str, actions: Collection[str]) -> str:
    """Error naming the actions `tool` offers, for a call that chose none."""
    return f"Error: {tool} requires an action. It takes: {', '.join(sorted(actions))}."


def stray_argument_error(action: str, arguments: dict, accepted: Collection[str]) -> str | None:
    """Error naming the arguments `action` does not take, or None when all are valid."""
    stray = sorted(n for n, value in arguments.items() if n != "action" and value and n not in accepted)
    if not stray:
        return None
    takes = ", ".join(sorted(accepted)) or "nothing else"
    return f"Error: action '{action}' does not take: {', '.join(stray)}. It takes: {takes}."


# Plane ids are UUIDs and a project identifier is a short code; both become URL path
# segments. Anything else in one ("../x", "id?per_page=1000") would send the call
# to a different resource than the argument names.
_ID = re.compile(r"[\w-]{1,64}", re.ASCII)
# external_id is the caller's own key from another system, and only ever a query value.
_NOT_PATH_IDS = frozenset({"external_id"})


def unsafe_id_error(arguments: dict) -> str | None:
    """Error naming an id argument that is not an id, or None when all are."""
    for name, value in arguments.items():
        if name in _NOT_PATH_IDS or not name.endswith(("_id", "_ids")):
            continue
        items = value if isinstance(value, list) else [value]
        for item in items:
            if not isinstance(item, str) or not item:
                continue
            if not all(_ID.fullmatch(part.strip()) for part in item.split(",") if part.strip()):
                return f"Error: {name} is not an id: {item!r}. Ids are UUIDs; list the resource to find one."
    return None


def _plane_address() -> str:
    try:
        return plane_base_url()
    except ConfigurationError:
        return "(no address configured)"


class ReportUnreachablePlane(Middleware):
    """Say that Plane could not be reached, without the address it was reached at.

    A connection error names the host and port that was dialled, which behind a
    proxy is an internal one (`api:8000`). The caller cannot act on that; the
    operator can, so the address the server is set to call goes to the log.
    """

    async def on_call_tool(self, context: MiddlewareContext, call_next):
        try:
            return await call_next(context)
        except ToolError as error:
            if not isinstance(error.__cause__, requests.RequestException):
                raise
            # The address the server is set to call, and the kind of failure. The
            # failure's own text carries the whole URL, query values included.
            logger.warning(
                "Plane MCP: request to Plane at %s failed: %s", _plane_address(), type(error.__cause__).__name__
            )
            raise ToolError(
                "Plane could not be reached (connection error or timeout). A write may or may not "
                "have been applied: read the record back before trying it again."
            ) from None


class ValidateActionArguments(Middleware):
    """Refuse a call whose action is absent, or whose arguments that action has no use for."""

    def __init__(self) -> None:
        self._accepted = action_arguments()

    async def on_call_tool(self, context: MiddlewareContext, call_next):
        arguments = getattr(context.message, "arguments", None)
        if isinstance(arguments, dict) and (message := self.rejection(context.message.name, arguments)):
            # The tool is one of ours by now. The message is not logged: it quotes the arguments.
            logger.warning("Plane MCP: refused a %s call before it ran", context.message.name)
            return refusal_result(message)
        return await call_next(context)

    def rejection(self, tool: str, arguments: dict) -> str | None:
        """The message refusing this call, or None to let it through."""
        by_action = self._accepted.get(tool)
        if by_action is None:
            # Not one of ours, so not our business.
            return None
        if "action" not in arguments:
            if len(by_action) == 1:
                # A single-operation tool takes no action parameter (its schema
                # omits it), so there is nothing to choose: validate the
                # arguments against its only action instead of demanding one.
                ((action, accepted),) = by_action.items()
                return stray_argument_error(action, arguments, accepted)
            # Pydantic names the parameter but not one permitted value, so a caller
            # that omitted the choice learns nothing it did not already know.
            return missing_action_error(tool, by_action)
        action = arguments["action"]
        if action not in by_action:
            # A present-but-wrong action is left alone: the Literal already reports
            # the permitted set, and a second opinion here would only muddle it.
            return None
        return stray_argument_error(action, arguments, by_action[action]) or unsafe_id_error(arguments)


class CoerceArguments(Middleware):
    """Repair arguments a client encoded as strings, before they are validated."""

    async def on_call_tool(self, context: MiddlewareContext, call_next):
        arguments = getattr(context.message, "arguments", None)
        if not arguments:
            return await call_next(context)

        schema = await self._schema(context)
        if schema is None:
            return await call_next(context)

        try:
            repaired, touched = coerce_arguments(arguments, schema)
        except Exception:  # noqa: BLE001 - never break a call that would have worked
            logger.exception("Plane MCP: argument coercion failed for %s; passing through", context.message.name)
            return await call_next(context)

        if touched:
            logger.warning(
                "Plane MCP: %s sent %s as string(s); decoded before validation",
                context.message.name,
                ", ".join(sorted(touched)),
            )
            context.message.arguments = repaired
        return await call_next(context)

    @staticmethod
    async def _schema(context: MiddlewareContext) -> dict | None:
        """The called tool's input schema, or None if it cannot be resolved."""
        server = getattr(context.fastmcp_context, "fastmcp", None)
        if server is None:
            return None
        try:
            tool = await server.get_tool(context.message.name)
        except Exception:  # noqa: BLE001 - an unknown tool is call_next's error to raise
            return None
        return getattr(tool, "parameters", None)


class PlaneLoggingMiddleware(StructuredLoggingMiddleware):
    """StructuredLoggingMiddleware that records which operation ran, not just which tool.

    A dispatch tool's name is not its operation -- `workitem` covers ten of them --
    so `action` is recorded beside it, on the start record as well as the end one.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._actions = {tool: frozenset(by_action) for tool, by_action in action_arguments().items()}

    def _operation(self, context: MiddlewareContext) -> dict[str, str]:
        """What the caller called, and which operation that is.

        This runs before the call is validated, so only a name the server has is
        recorded: anything else is the caller's text, logged even with payloads off.
        """
        if context.method != "tools/call":
            return {}
        tool = getattr(context.message, "name", None)
        actions = self._actions.get(tool) if isinstance(tool, str) else None
        if actions is None:
            return {"tool": UNKNOWN}
        fields = {"tool": tool}
        arguments = getattr(context.message, "arguments", None)
        action = arguments.get("action") if isinstance(arguments, dict) else None
        if action is not None:
            fields["action"] = action if isinstance(action, str) and action in actions else UNKNOWN
        return fields

    def _create_before_message(self, context: MiddlewareContext, *args: Any, **kwargs: Any) -> dict:
        return super()._create_before_message(context, *args, **kwargs) | self._operation(context)

    def _create_after_message(self, context: MiddlewareContext, start_time: float) -> dict:
        return super()._create_after_message(context, start_time) | self._operation(context)

    def _create_error_message(self, context: MiddlewareContext, start_time: float, error: Exception) -> dict:
        message = super()._create_error_message(context, start_time, error) | self._operation(context)
        if not self.include_payloads:
            message["error"], message["error_type"] = error_summary(error)
        return message
