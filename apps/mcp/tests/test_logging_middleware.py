# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What the logging middleware records about a call before the call is validated."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastmcp.exceptions import ToolError

from plane_mcp.client import HttpError
from plane_mcp.config import ConfigurationError
from plane_mcp.middleware import UNKNOWN, PlaneLoggingMiddleware, error_summary


def _operation(name, arguments, method="tools/call"):
    context = SimpleNamespace(method=method, message=SimpleNamespace(name=name, arguments=arguments))
    return PlaneLoggingMiddleware(include_payloads=False)._operation(context)


def test_a_real_tool_and_action_are_recorded():
    assert _operation("workspace", {"action": "retrieve"}) == {"tool": "workspace", "action": "retrieve"}


def test_a_call_without_an_action_records_the_tool_alone():
    assert _operation("workspace", {}) == {"tool": "workspace"}


@pytest.mark.parametrize("action", ["text the caller wrote", "", ["retrieve"], {"a": 1}, 7])
def test_an_action_the_tool_does_not_have_is_not_recorded_as_sent(action):
    """The record is written before validation, and with payload logging off."""
    assert _operation("workspace", {"action": action}) == {"tool": "workspace", "action": UNKNOWN}


@pytest.mark.parametrize("name", ["text the caller wrote", "", None])
def test_a_tool_the_server_does_not_have_is_not_recorded_as_sent(name):
    assert _operation(name, {"action": "retrieve"}) == {"tool": UNKNOWN}


def test_arguments_that_are_not_an_object_record_the_tool_alone():
    assert _operation("workspace", None) == {"tool": "workspace"}


def test_other_methods_record_nothing():
    assert _operation("workspace", {"action": "retrieve"}, method="tools/list") == {}


# --- what an error record says ------------------------------------------------

SENT = "Quarterly numbers, not for sharing"


def _tool_error(cause: Exception) -> ToolError:
    """A tool's failure as it reaches the middleware: FastMCP's ToolError, with what was raised as its cause."""
    try:
        raise ToolError(f"Error calling tool 'workspace': {cause}") from cause
    except ToolError as error:
        return error


def _error_message(error: Exception, *, payloads: bool) -> dict:
    context = SimpleNamespace(
        type="request",
        method="tools/call",
        source="client",
        message=SimpleNamespace(name="workspace", arguments={"action": "retrieve"}),
    )
    return PlaneLoggingMiddleware(include_payloads=payloads)._create_error_message(context, 0.0, error)


def test_an_error_plane_answered_is_recorded_as_its_status():
    """Plane's answer quotes what it was sent, and that is record content."""
    error = _tool_error(HttpError("HTTP 400: Bad Request", 400, {"name": [f"{SENT} is already taken"]}))

    message = _error_message(error, payloads=False)

    assert message["error"].startswith("HTTP 400 from Plane")
    assert message["error_type"] == "HttpError"
    assert message["tool"] == "workspace" and message["action"] == "retrieve"
    assert SENT not in str(message)


def test_any_other_error_is_recorded_as_its_kind():
    message = _error_message(_tool_error(ValueError(f"Unsupported content type for file {SENT!r}")), payloads=False)

    assert message["error"].startswith("ValueError (text withheld")
    assert message["error_type"] == "ValueError"
    assert SENT not in str(message)


def test_an_error_about_the_servers_own_settings_is_recorded_whole():
    assert error_summary(ConfigurationError("PLANE_BASE_URL is not set.")) == (
        "PLANE_BASE_URL is not set.",
        "ConfigurationError",
    )


def test_an_error_is_recorded_whole_when_payload_logging_is_on():
    error = _tool_error(HttpError("HTTP 400: Bad Request", 400, {"name": [f"{SENT} is already taken"]}))

    assert SENT in _error_message(error, payloads=True)["error"]
