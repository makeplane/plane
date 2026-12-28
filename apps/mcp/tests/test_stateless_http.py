# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The HTTP app is stateless: a request needs no session, and none is handed out.

A stateful server keeps one object per session for as long as the process lives,
and behind more than one replica a session only exists on the replica that made
it. This goes through `build_http_app`, the app the server actually runs.
"""

from __future__ import annotations

import httpx
import pytest
from starlette.testclient import TestClient

import plane_mcp.__main__ as entry
import plane_mcp.auth.plane_header_auth_provider as provider_module

HEADERS = {
    "Authorization": "Bearer key-1",
    "X-Workspace-Slug": "acme",
    "Accept": "application/json, text/event-stream",
}
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "0"},
    },
}
LIST_TOOLS = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}


@pytest.fixture
def client(monkeypatch):
    """The real app, with Plane accepting every key."""
    monkeypatch.setenv("PLANE_BASE_URL", "http://plane.invalid")
    monkeypatch.delenv("PLANE_INTERNAL_BASE_URL", raising=False)
    real_client = httpx.AsyncClient
    accept = httpx.MockTransport(lambda request: httpx.Response(200, json={"id": "u1"}))
    monkeypatch.setattr(
        provider_module.httpx, "AsyncClient", lambda *args, **kwargs: real_client(*args, transport=accept, **kwargs)
    )
    with TestClient(entry.build_http_app("/mcp"), raise_server_exceptions=False) as test_client:
        yield test_client


def test_initialize_hands_out_no_session(client):
    response = client.post("/mcp/http/api-key/mcp", json=INITIALIZE, headers=HEADERS)

    assert response.status_code == 200
    assert "mcp-session-id" not in response.headers


def test_a_request_is_served_without_an_initialize_before_it(client):
    """Any replica can answer any request."""
    response = client.post("/mcp/http/api-key/mcp", json=LIST_TOOLS, headers=HEADERS)

    assert response.status_code == 200
    assert '"workitem"' in response.text


def test_the_answer_is_json_not_an_event_stream(client):
    """An event stream is closed when the server is told to stop, cutting off a running call."""
    response = client.post("/mcp/http/api-key/mcp", json=LIST_TOOLS, headers=HEADERS)

    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["result"]["tools"]
