# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Deterministic tests for how argument validation errors reach the caller.

A refused call comes back as an `Error: ...` text naming what to send instead,
flagged as an MCP error result (`isError`), and never reaches Plane.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastmcp import Client, FastMCP

from plane_mcp.tools import register_tools
from plane_mcp.tools.workitem import PRIORITIES, register
from tests.tools._fakeapi import FakeAPI

PROJECT = "00000000-0000-0000-0000-000000000001"

WORK_ITEMS = f"workspaces/test-ws/projects/{PROJECT}/work-items/"


@pytest.fixture
def test_server():
    """An isolated FastMCP test server with the tools registered as the real server registers them."""
    server = FastMCP("test-server")
    register_tools(server)
    return server


def _plane(api):
    return patch("plane_mcp.tools.workitem.get_plane_client_context", return_value=(api, "test-ws"))


@pytest.mark.anyio
@pytest.mark.parametrize("invalid_priority", ["URGENT", "critical", "p1", "priority:urgent"])
async def test_invalid_priority_is_refused_with_an_error_text(test_server: FastMCP, invalid_priority: str):
    """An invalid priority is refused with the permitted values, before any request is sent."""
    api = FakeAPI()
    arguments = {"action": "create", "project_id": PROJECT, "name": "n", "priority": invalid_priority}

    with _plane(api):
        async with Client(test_server) as client:
            res = await client.call_tool_mcp("workitem", arguments)
            assert len(res.content) > 0
            error_msg = res.content[0].text
            assert res.isError is True
            assert error_msg.startswith("Error: priority must be one of:")
            assert "urgent" in error_msg

    assert api.calls == []


@pytest.mark.anyio
@pytest.mark.parametrize("invalid_expand", ["created_by", "assignees,parent", "unknown_field"])
async def test_invalid_expand_is_refused_with_an_error_text(test_server: FastMCP, invalid_expand: str):
    """An expand naming something the API does not take must be refused before any call."""
    api = FakeAPI()
    arguments = {"action": "list", "project_id": PROJECT, "expand": invalid_expand}

    with _plane(api):
        async with Client(test_server) as client:
            res = await client.call_tool_mcp("workitem", arguments)
            error_msg = res.content[0].text
            assert res.isError is True
            assert error_msg.startswith("Error: expand does not take:")
            assert "assignees" in error_msg

    assert api.calls == []


@pytest.mark.anyio
async def test_a_missing_required_argument_is_named(test_server: FastMCP):
    """A call lacking what its action requires names it."""
    api = FakeAPI()

    with _plane(api):
        async with Client(test_server) as client:
            res = await client.call_tool_mcp("workitem", {"action": "create", "project_id": PROJECT})
            assert res.isError is True
            assert res.content[0].text == "Error: action 'create' requires: name."

    assert api.calls == []


@pytest.mark.anyio
@pytest.mark.parametrize("valid_priority", list(PRIORITIES))
async def test_valid_priority_dispatches_cleanly(test_server: FastMCP, valid_priority: str):
    """Every permitted priority must reach the API and return a result."""
    api = FakeAPI()
    api.on("POST", "work-items", {"id": "w1", "priority": valid_priority})

    with _plane(api):
        async with Client(test_server) as client:
            res = await client.call_tool_mcp(
                "workitem",
                {"action": "create", "project_id": PROJECT, "name": "n", "priority": valid_priority},
            )
            assert res.isError is False
            assert len(res.content) > 0

    call = api.only()
    assert (call.method, call.path) == ("POST", WORK_ITEMS)
    assert call.data["priority"] == valid_priority


@pytest.mark.anyio
async def test_valid_expand_dispatches_cleanly(test_server: FastMCP):
    """Permitted expand values reach the API as one query parameter."""
    api = FakeAPI()

    with _plane(api):
        async with Client(test_server) as client:
            res = await client.call_tool_mcp(
                "workitem",
                {"action": "list", "project_id": PROJECT, "expand": "assignees,labels"},
            )
            assert res.isError is False

    call = api.only()
    assert (call.method, call.path) == ("GET", WORK_ITEMS)
    assert call.params == {"expand": "assignees,labels", "per_page": 100}


@pytest.mark.anyio
async def test_unfiltered_list_preserves_behavior(test_server: FastMCP):
    """A list with no optional arguments continues to succeed and asks for one bounded page."""
    api = FakeAPI()

    with _plane(api):
        async with Client(test_server) as client:
            res = await client.call_tool_mcp("workitem", {"action": "list", "project_id": PROJECT})
            assert res.isError is False

    call = api.only()
    assert (call.method, call.path) == ("GET", WORK_ITEMS)
    assert call.params == {"per_page": 100}


@pytest.mark.anyio
async def test_workitem_tool_schema_stability(test_server: FastMCP):
    """Workitem tool parameters and schema remain stable."""
    async with Client(test_server) as client:
        tools = await client.list_tools()
        workitem_tool = next((t for t in tools if t.name == "workitem"), None)
        assert workitem_tool is not None
        schema_props = workitem_tool.inputSchema.get("properties", {})
        for name in ("action", "project_id", "workitem_id", "priority", "expand", "fields", "cursor"):
            assert name in schema_props
        assert schema_props["priority"].get("type") == "string"
        assert schema_props["expand"].get("type") == "string"
        for val in ("urgent", "high", "medium", "low", "none"):
            assert val in PRIORITIES


@pytest.mark.anyio
@pytest.mark.parametrize(
    "failure",
    [
        "requests.exceptions.ConnectionError",
        "requests.exceptions.ReadTimeout",
    ],
)
async def test_an_unreachable_plane_is_reported_without_its_address(failure, caplog, monkeypatch):
    """A connection error names the host that was dialled, which behind a proxy is an internal one."""
    import requests

    from plane_mcp.middleware import ReportUnreachablePlane

    error = {
        "requests.exceptions.ConnectionError": requests.exceptions.ConnectionError,
        "requests.exceptions.ReadTimeout": requests.exceptions.ReadTimeout,
    }[failure]("HTTPConnectionPool(host='api', port=8000): Max retries exceeded with url: /api/v1/x?search=SENT")
    monkeypatch.delenv("PLANE_INTERNAL_BASE_URL", raising=False)
    monkeypatch.setenv("PLANE_BASE_URL", "http://api:8000")
    server = FastMCP("test-server")
    server.add_middleware(ReportUnreachablePlane())
    register(server)
    api = FakeAPI()
    api.on("GET", "work-items", error)

    with patch("plane_mcp.tools.workitem.get_plane_client_context", return_value=(api, "ws")):
        async with Client(server) as client:
            result = await client.call_tool("workitem", {"action": "list", "project_id": PROJECT}, raise_on_error=False)

    text = result.content[0].text
    assert result.is_error
    assert "Plane could not be reached" in text
    assert "api" not in text.replace("applied", "") and "8000" not in text
    (warning,) = [record for record in caplog.records if record.levelname == "WARNING"]
    # The address the server is set to call, for the operator, and the kind of failure.
    assert warning.args == ("http://api:8000", failure.rpartition(".")[2])
    assert "SENT" not in caplog.text, "the URL carries query values, which are what the caller sent"


@pytest.mark.anyio
async def test_an_error_plane_answered_with_is_passed_on_unchanged():
    from plane_mcp.middleware import ReportUnreachablePlane

    server = FastMCP("test-server")
    server.add_middleware(ReportUnreachablePlane())
    register(server)
    api = FakeAPI()
    api.on("GET", "work-items", {"detail": "no access"}, status=403)

    with patch("plane_mcp.tools.workitem.get_plane_client_context", return_value=(api, "ws")):
        async with Client(server) as client:
            result = await client.call_tool("workitem", {"action": "list", "project_id": PROJECT}, raise_on_error=False)

    assert result.is_error
    assert "403" in result.content[0].text


@pytest.mark.anyio
@pytest.mark.parametrize("blank", [[""], [" "], [","]], ids=repr)
@pytest.mark.parametrize("field", ["assignees", "labels"])
async def test_a_list_that_names_nobody_is_refused_not_sent_as_a_clear(test_server: FastMCP, field: str, blank):
    """`[""]` is not `[]`: sent on as an empty list it would remove every assignee or label."""
    api = FakeAPI()
    arguments = {"action": "update", "project_id": PROJECT, "workitem_id": PROJECT, field: blank}

    with _plane(api):
        async with Client(test_server) as client:
            res = await client.call_tool_mcp("workitem", arguments)

    assert res.isError is True
    assert f"{field} has an entry with no id in it" in res.content[0].text
    assert api.calls == []


@pytest.mark.anyio
@pytest.mark.parametrize("field", ["assignees", "labels"])
async def test_an_empty_list_still_clears(test_server: FastMCP, field: str):
    api = FakeAPI()
    arguments = {"action": "update", "project_id": PROJECT, "workitem_id": PROJECT, field: []}

    with _plane(api):
        async with Client(test_server) as client:
            res = await client.call_tool_mcp("workitem", arguments)

    assert res.isError is False
    assert api.only().data == {field: []}
