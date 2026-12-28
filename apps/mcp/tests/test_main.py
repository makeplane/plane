# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Process entry point: URL layout, mode selection, startup checks, log shape."""

from __future__ import annotations

import json
import logging
import sys

import pytest
from starlette.testclient import TestClient

import plane_mcp.__main__ as entry
from plane_mcp.client import HttpError
from plane_mcp.config import ConfigurationError

INITIALIZE = {"jsonrpc": "2.0", "method": "initialize", "id": 1}


# --- where the endpoint lives -------------------------------------------------


@pytest.mark.parametrize(
    ("prefix", "path"),
    [
        ("", "/http/api-key"),
        ("/mcp-svc", "/mcp-svc/http/api-key"),
        ("/mcp-svc/", "/mcp-svc/http/api-key"),
        ("/a/b//", "/a/b/http/api-key"),
    ],
)
def test_api_key_path(prefix, path):
    assert entry.api_key_path(prefix) == path


def test_api_key_path_defaults_to_no_prefix():
    assert entry.api_key_path() == "/http/api-key"


@pytest.fixture
def post():
    """POST an unauthenticated initialize to `path` on an app built for `prefix`."""

    def send(prefix: str, path: str):
        with TestClient(entry.build_http_app(prefix), raise_server_exceptions=False) as client:
            return client.post(path, json=INITIALIZE)

    return send


def test_the_endpoint_is_served_at_http_api_key_mcp(post):
    """The real path asks for credentials (401); every other path does not exist."""
    assert post("", "/http/api-key/mcp").status_code == 401
    assert post("", "/mcp").status_code == 404


def test_the_401_asks_for_a_bearer_token(post):
    assert post("", "/http/api-key/mcp").headers["www-authenticate"].startswith("Bearer")


def test_a_prefix_moves_the_endpoint_and_leaves_nothing_behind(post):
    assert post("/mcp-svc", "/mcp-svc/http/api-key/mcp").status_code == 401
    assert post("/mcp-svc", "/http/api-key/mcp").status_code == 404
    assert post("/mcp-svc", "/mcp").status_code == 404


def test_a_trailing_slash_on_the_prefix_changes_nothing(post):
    assert post("/mcp-svc/", "/mcp-svc/http/api-key/mcp").status_code == 401
    assert post("/mcp-svc/", "/http/api-key/mcp").status_code == 404


def test_the_unprefixed_endpoint_is_not_served_under_a_prefix_elsewhere(post):
    assert post("", "/mcp-svc/http/api-key/mcp").status_code == 404


def test_the_app_answers_a_cors_preflight(post):
    with TestClient(entry.build_http_app(), raise_server_exceptions=False) as client:
        response = client.options(
            "/http/api-key/mcp",
            headers={"Origin": "https://client.example", "Access-Control-Request-Method": "POST"},
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"


# --- main() -------------------------------------------------------------------


@pytest.fixture
def launched(monkeypatch):
    """Run main() without starting anything; record what it would have started."""
    started: dict = {}

    class FakeServer:
        def run(self, show_banner=True):
            # stdout carries the protocol and stderr lands in the client's log, so no banner.
            started["stdio"] = not show_banner

    monkeypatch.setattr(entry, "get_stdio_mcp", lambda: FakeServer())
    monkeypatch.setattr(entry.uvicorn, "run", lambda app, **kwargs: started.update(http=(app, kwargs)))
    monkeypatch.setattr(entry, "configure_json_logging", lambda *names: started.setdefault("logging", names))
    monkeypatch.setenv("PLANE_BASE_URL", "http://plane.invalid")
    monkeypatch.setenv("PLANE_API_KEY", "k")
    monkeypatch.setenv("PLANE_WORKSPACE_SLUG", "acme")
    monkeypatch.delenv("PLANE_INTERNAL_BASE_URL", raising=False)
    monkeypatch.delenv("MCP_PATH_PREFIX", raising=False)

    def run(*args: str) -> dict:
        monkeypatch.setattr(sys, "argv", ["plane-mcp", *args])
        entry.main()
        return started

    return run


def test_an_unknown_mode_exits_naming_the_valid_modes(launched):
    with pytest.raises(SystemExit) as caught:
        launched("websocket")

    message = str(caught.value.code)
    assert "'websocket'" in message
    assert "stdio" in message and "http" in message


def test_no_mode_means_stdio(launched):
    assert launched() == {"stdio": True}


def test_stdio_mode_runs_the_stdio_server(launched):
    assert launched("stdio") == {"stdio": True}


def test_stdio_mode_requires_an_api_key(launched, monkeypatch):
    monkeypatch.delenv("PLANE_API_KEY")

    with pytest.raises(ValueError, match="PLANE_API_KEY"):
        launched("stdio")


def test_stdio_mode_requires_a_workspace_slug(launched, monkeypatch):
    monkeypatch.delenv("PLANE_WORKSPACE_SLUG")

    with pytest.raises(ValueError, match="PLANE_WORKSPACE_SLUG"):
        launched("stdio")


@pytest.mark.parametrize("mode", ["stdio", "http"])
def test_every_mode_requires_a_plane_base_url(launched, monkeypatch, mode):
    monkeypatch.delenv("PLANE_BASE_URL")

    with pytest.raises(ConfigurationError, match="PLANE_BASE_URL"):
        launched(mode)


def test_the_internal_url_satisfies_the_base_url_check(launched, monkeypatch):
    monkeypatch.delenv("PLANE_BASE_URL")
    monkeypatch.setenv("PLANE_INTERNAL_BASE_URL", "http://api:8000")

    assert launched("stdio") == {"stdio": True}


def test_http_mode_needs_no_key_or_slug_in_the_environment(launched, monkeypatch):
    """Each HTTP request brings its own key and workspace."""
    monkeypatch.delenv("PLANE_API_KEY")
    monkeypatch.delenv("PLANE_WORKSPACE_SLUG")

    started = launched("http")

    app, kwargs = started["http"]
    assert kwargs["port"] == entry.HTTP_PORT
    assert kwargs["host"] == "0.0.0.0"


def test_http_mode_serves_the_prefixed_app(launched, monkeypatch):
    monkeypatch.setenv("MCP_PATH_PREFIX", "/mcp-svc")

    app, _ = launched("http")["http"]

    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.post("/mcp-svc/http/api-key/mcp", json=INITIALIZE).status_code == 401
        assert client.post("/http/api-key/mcp", json=INITIALIZE).status_code == 404


def test_http_mode_logs_as_json_on_the_uvicorn_loggers(launched):
    assert launched("http")["logging"] == ("uvicorn", "uvicorn.error")


def test_uvicorn_is_not_left_to_replace_the_json_handlers(launched):
    """Its default log config puts plain-text handlers on the same loggers when it starts."""
    _, options = launched("http")["http"]

    assert "log_config" in options and options["log_config"] is None


def test_uvicorn_started_this_way_keeps_the_json_handlers(monkeypatch):
    """The real `uvicorn.Config`, with the options main() passes: the handlers set first are still there."""
    import logging

    import uvicorn

    monkeypatch.setattr(logging.getLogger("uvicorn"), "handlers", [])
    monkeypatch.setattr(logging.getLogger("uvicorn.error"), "handlers", [])
    entry.configure_json_logging("uvicorn", "uvicorn.error")
    before = list(logging.getLogger("uvicorn").handlers)

    uvicorn.Config(app=lambda *a: None, log_level="info", log_config=None, access_log=False)

    handlers = logging.getLogger("uvicorn").handlers
    assert handlers == before and handlers, "uvicorn replaced the handlers"
    assert all(isinstance(handler.formatter, entry.JSONFormatter) for handler in handlers)


# --- logging ------------------------------------------------------------------


def _record(message, *, level=logging.INFO, exc_info=None, **extra) -> logging.LogRecord:
    record = logging.LogRecord("fastmcp.test", level, __file__, 1, message, None, exc_info)
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def _format(record) -> dict:
    return json.loads(entry.JSONFormatter().format(record))


def test_a_json_message_has_its_keys_promoted():
    entry_ = _format(_record(json.dumps({"event": "request_end", "tool": "workitem", "action": "list"})))

    assert entry_["event"] == "request_end"
    assert entry_["tool"] == "workitem"
    assert entry_["action"] == "list"
    assert "message" not in entry_
    assert entry_["level"] == "INFO"
    assert entry_["logger"] == "fastmcp.test"
    assert "timestamp" in entry_


def test_a_plain_message_is_kept_as_message():
    assert _format(_record("hello"))["message"] == "hello"


def test_a_json_message_that_is_not_an_object_is_kept_as_message():
    assert _format(_record("[1, 2]"))["message"] == "[1, 2]"


def test_the_workspace_slug_is_included_when_known():
    assert _format(_record("hi", workspace_slug="acme"))["workspace_slug"] == "acme"


def test_the_workspace_slug_is_left_out_when_unknown():
    assert "workspace_slug" not in _format(_record("hi", workspace_slug=None))


def test_an_exception_is_reported_by_message_and_type():
    try:
        raise KeyError("boom")
    except KeyError:
        exc_info = sys.exc_info()

    entry_ = _format(_record("failed", level=logging.ERROR, exc_info=exc_info))

    assert entry_["error_type"] == "KeyError"
    assert "boom" in entry_["error"]


def test_the_filter_falls_back_to_the_configured_workspace(monkeypatch):
    monkeypatch.setenv("PLANE_WORKSPACE_SLUG", "from-env")
    record = _record("hi")

    assert entry.WorkspaceContextFilter().filter(record) is True
    assert record.workspace_slug == "from-env"


def test_the_filter_prefers_the_requests_workspace(monkeypatch):
    class Token:
        claims = {"workspace_slug": "from-token"}

    monkeypatch.setenv("PLANE_WORKSPACE_SLUG", "from-env")
    monkeypatch.setattr(entry, "get_access_token", lambda: Token())
    record = _record("hi")

    entry.WorkspaceContextFilter().filter(record)

    assert record.workspace_slug == "from-token"


def test_the_filter_never_breaks_a_log_line(monkeypatch):
    def broken():
        raise RuntimeError("no context")

    monkeypatch.setattr(entry, "get_access_token", broken)
    record = _record("hi")

    assert entry.WorkspaceContextFilter().filter(record) is True
    assert record.workspace_context_enrichment_error == "RuntimeError"


def test_json_logging_goes_to_stderr_not_stdout():
    """In stdio mode stdout is the protocol channel."""
    logger = logging.getLogger("plane-test-logger")
    try:
        entry.configure_json_logging("plane-test-logger")
        (handler,) = logger.handlers
        assert handler.stream is sys.stderr
        assert isinstance(handler.formatter, entry.JSONFormatter)
        assert logger.propagate is False
    finally:
        logger.handlers.clear()


@pytest.fixture
def plane_answers(monkeypatch):
    """Make Plane answer key validation with `status`, or fail to answer at all."""
    import httpx

    import plane_mcp.auth.plane_header_auth_provider as provider_module

    seen: list[httpx.Request] = []
    real_client = httpx.AsyncClient

    def answers(status: int | None):
        def handle(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            if status is None:
                raise httpx.ConnectError("unreachable")
            return httpx.Response(status, json={})

        monkeypatch.setattr(
            provider_module.httpx,
            "AsyncClient",
            lambda *args, **kwargs: real_client(*args, transport=httpx.MockTransport(handle), **kwargs),
        )
        return seen

    return answers


def _post_with(key: str, slug: str):
    with TestClient(entry.build_http_app(""), raise_server_exceptions=False) as client:
        return client.post(
            "/http/api-key/mcp",
            json=INITIALIZE,
            headers={"Authorization": f"Bearer {key}", "X-Workspace-Slug": slug},
        )


@pytest.mark.parametrize("status", [None, 429, 500, 502, 503])
def test_plane_failing_to_answer_is_not_reported_as_a_bad_key(status, plane_answers):
    """A 401 tells a client to discard its credentials; a good key must survive an upstream blip."""
    plane_answers(status)

    response = _post_with("key-1", "acme")

    assert response.status_code == 503
    assert response.headers["retry-after"] == "5"
    assert response.json()["error"] == "temporarily_unavailable"
    assert "www-authenticate" not in response.headers


@pytest.mark.parametrize("status", [401, 403])
def test_a_key_plane_rejects_is_still_a_401(status, plane_answers):
    seen = plane_answers(status)

    response = _post_with("key-1", "acme")

    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Bearer")
    assert len(seen) == 1, "the verifier must reuse the answer the first check got"


def test_a_rejected_key_is_told_to_fix_the_key_not_to_sign_in_again(plane_answers):
    """The framework's own 401 advises clearing tokens and registering again, which is OAuth advice."""
    plane_answers(401)

    response = _post_with("key-1", "acme")

    described = response.json()["error_description"]
    assert response.json()["error"] == "invalid_token"
    assert "Plane rejected this API key" in described
    assert "re-register" not in described
    assert described in response.headers["www-authenticate"]


def test_a_key_sent_without_a_workspace_slug_is_told_which_header_is_missing(plane_answers):
    seen = plane_answers(200)

    with TestClient(entry.build_http_app(""), raise_server_exceptions=False) as client:
        response = client.post("/http/api-key/mcp", json=INITIALIZE, headers={"Authorization": "Bearer key-1"})

    assert response.status_code == 400
    assert response.json()["error"] == "invalid_request"
    assert "X-Workspace-Slug header is missing" in response.json()["error_description"]
    assert seen == []


def test_a_slug_that_reads_as_a_path_is_a_bad_request(plane_answers):
    seen = plane_answers(200)

    response = _post_with("key-1", "acme/../other")

    assert response.status_code == 400
    assert response.json()["error"] == "invalid_request"
    assert seen == []


def test_stdio_mode_refuses_a_slug_that_is_not_a_slug(launched, monkeypatch):
    monkeypatch.setenv("PLANE_API_KEY", "key-1")
    monkeypatch.setenv("PLANE_WORKSPACE_SLUG", "acme/../other")

    with pytest.raises(ValueError, match="PLANE_WORKSPACE_SLUG is not a workspace slug"):
        launched("stdio")


# --- what the log keeps to itself ----------------------------------------------

SHAPE_ERROR = (
    "3 validation errors for Project\nname\n  Input should be a valid string "
    "[type=string_type, input_value={'SECRET': 1}, input_type=dict]"
)


def _withheld(record: logging.LogRecord) -> dict:
    entry.WithholdValues().filter(record)
    return json.loads(entry.JSONFormatter().format(record))


def _error_record(message: str, exc: Exception | None = None) -> logging.LogRecord:
    exc_info = (type(exc), exc, None) if exc else None
    return logging.LogRecord("fastmcp.server.server", logging.ERROR, __file__, 1, message, None, exc_info)


@pytest.mark.parametrize(
    "record",
    [
        _error_record(json.dumps({"event": "request_error", "tool": "project", "error": SHAPE_ERROR})),
        _error_record("Invalid arguments for tool 'project': [{'type': 'string_type', 'input': {'SECRET': 1}}]"),
        _error_record("Error calling tool 'project'", ValueError(SHAPE_ERROR)),
    ],
    ids=["middleware", "server", "exception"],
)
def test_values_plane_sent_stay_out_of_the_log(record, monkeypatch):
    """A validation error quotes the values it choked on, and those are work item content."""
    monkeypatch.setattr(entry, "LOG_PAYLOADS", False)

    logged = _withheld(record)

    assert "SECRET" not in json.dumps(logged)
    assert "values withheld" in json.dumps(logged)
    assert "project" in json.dumps(logged).lower(), "what failed is still named"


def test_they_are_logged_when_payload_logging_is_on(monkeypatch):
    monkeypatch.setattr(entry, "LOG_PAYLOADS", True)

    assert "SECRET" in json.dumps(_withheld(_error_record("Error calling tool 'project'", ValueError(SHAPE_ERROR))))


def test_an_error_plane_answered_is_logged_as_its_status(monkeypatch):
    """Plane's answer repeats what it was sent, so only its status is logged."""
    monkeypatch.setattr(entry, "LOG_PAYLOADS", False)
    error = HttpError("HTTP 400: Bad Request", 400, {"name": ["SECRET is already taken"]})

    logged = _withheld(_error_record("Error calling tool 'project'", error))

    assert logged["error"].startswith("HTTP 400 from Plane")
    assert logged["error_type"] == "HttpError"
    assert "SECRET" not in json.dumps(logged)


def test_any_other_error_is_logged_as_its_kind(monkeypatch):
    monkeypatch.setattr(entry, "LOG_PAYLOADS", False)

    logged = _withheld(_error_record("Error calling tool 'project'", ValueError("no such file: 'SECRET.pdf'")))

    assert logged["error"].startswith("ValueError (text withheld")
    assert logged["error_type"] == "ValueError"
    assert "SECRET" not in json.dumps(logged)
