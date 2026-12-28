# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Which workspace a connection is bound to, and that every surface agrees on it.

A caller on a hosted client has no other way to learn the binding: the slug is
resolved from credentials it never sees. `current_workspace` reports it, and the
guarantee worth testing is that it reports the slug the tools actually act on --
a report that could disagree with them would be worse than none.

Plus the API client itself (`PlaneAPI`): where it sends a request, what
credentials the request carries, and what it makes of the answer.
"""

from __future__ import annotations

import json
import time

import pytest
import requests
from fastmcp.server.auth.auth import AccessToken

from plane_mcp import client as client_module
from plane_mcp.client import REQUEST_TIMEOUT, HttpError, PlaneAPI, current_workspace, get_plane_client_context
from plane_mcp.config import ConfigurationError

BASE = "http://plane.invalid"


def _token(*, key: str = "token-key", **claims) -> AccessToken:
    return AccessToken(
        token=key, client_id="c", scopes=["read", "write"], expires_at=int(time.time()) + 3600, claims=claims
    )


# The claims the header provider really issues (plane_header_auth_provider.py).
# stdio has no provider, so no token at all.
CONNECTIONS = {
    "header": _token(auth_method="api_key_header", workspace_slug="acme"),
    "stdio": None,
}


@pytest.fixture
def connected(monkeypatch):
    """Bind the process to one connection, as the transport would."""
    monkeypatch.setenv("PLANE_WORKSPACE_SLUG", "acme")
    monkeypatch.setenv("PLANE_API_KEY", "env-key")

    def bind(kind: str) -> None:
        monkeypatch.setattr(client_module, "get_access_token", lambda: CONNECTIONS[kind])

    return bind


@pytest.mark.parametrize(("kind", "via"), [("header", "api_key_header"), ("stdio", "environment")])
def test_a_connection_reports_its_slug_and_how_it_authenticated(kind, via, connected):
    connected(kind)

    assert current_workspace() == {"slug": "acme", "connected_via": via}


@pytest.mark.parametrize("kind", sorted(CONNECTIONS))
def test_the_reported_slug_is_the_one_every_tool_acts_on(kind, connected):
    connected(kind)

    assert current_workspace()["slug"] == get_plane_client_context().workspace_slug


def test_stdio_uses_the_key_and_slug_from_the_environment(connected, monkeypatch):
    connected("stdio")
    monkeypatch.setenv("PLANE_WORKSPACE_SLUG", "from-env")
    monkeypatch.setenv("PLANE_API_KEY", "key-from-env")

    context = get_plane_client_context()

    assert context.workspace_slug == "from-env"
    assert context.client.api_key == "key-from-env"
    assert context.client.base_url == f"{BASE}/api/v1"


def test_a_token_connection_uses_the_tokens_key_and_slug(monkeypatch):
    """The request's key and slug win; the environment is not consulted."""
    monkeypatch.setenv("PLANE_WORKSPACE_SLUG", "from-env")
    monkeypatch.setenv("PLANE_API_KEY", "key-from-env")
    monkeypatch.setattr(
        client_module,
        "get_access_token",
        lambda: _token(key="key-from-request", auth_method="api_key_header", workspace_slug="from-request"),
    )

    context = get_plane_client_context()

    assert context.workspace_slug == "from-request"
    assert context.client.api_key == "key-from-request"


def test_the_client_talks_to_the_internal_url_when_one_is_set(connected, monkeypatch):
    connected("stdio")
    monkeypatch.setenv("PLANE_INTERNAL_BASE_URL", "http://api:8000/")

    assert get_plane_client_context().client.base_url == "http://api:8000/api/v1"


def test_a_token_without_a_method_is_still_a_header_connection(monkeypatch):
    """A token is never the environment: that is stdio, which has none."""
    monkeypatch.setattr(client_module, "get_access_token", lambda: _token(workspace_slug="acme"))

    assert current_workspace()["connected_via"] == "api_key_header"


def test_a_token_without_a_slug_does_not_borrow_the_environments(connected, monkeypatch):
    """A token's claim is authoritative even when empty. Falling back to the
    environment would report -- and act on -- a workspace the token was never
    granted."""
    monkeypatch.setattr(client_module, "get_access_token", lambda: _token(auth_method="api_key_header"))

    assert current_workspace()["slug"] == ""
    assert get_plane_client_context().workspace_slug == ""


def test_with_neither_token_nor_environment_there_is_no_slug_and_no_client(monkeypatch):
    """No key means no client: one is not built to call the API anonymously."""
    monkeypatch.delenv("PLANE_WORKSPACE_SLUG")
    monkeypatch.delenv("PLANE_API_KEY")
    monkeypatch.setattr(client_module, "get_access_token", lambda: None)

    assert current_workspace() == {"slug": "", "connected_via": "environment"}
    with pytest.raises(ConfigurationError, match="No Plane API key"):
        get_plane_client_context()


# --- the API client -----------------------------------------------------------

REASONS = {200: "OK", 204: "No Content", 302: "Found", 400: "Bad Request", 404: "Not Found", 500: "Server Error"}


def _answer(status: int = 200, body=None, *, content_type: str = "application/json", headers=None) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response.reason = REASONS.get(status, "")
    response.headers["content-type"] = content_type
    response.headers.update(headers or {})
    if body is None:
        response._content = b""
    else:
        response._content = body.encode() if isinstance(body, str) else json.dumps(body).encode()
    return response


class Wire:
    """What the client's session was asked to send, and what it is told came back."""

    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.answers: list[requests.Response] = []


@pytest.fixture
def wire(monkeypatch):
    """Capture what the client's session sends, and answer without any network."""
    wire = Wire()

    def request(self, method, url, **kwargs):
        wire.sent.append({"method": method, "url": url, **kwargs})
        return wire.answers.pop(0) if wire.answers else _answer(200, {"ok": True})

    monkeypatch.setattr(requests.Session, "request", request)
    monkeypatch.setattr(client_module, "get_access_token", lambda: None)
    monkeypatch.setenv("PLANE_API_KEY", "env-key")
    monkeypatch.setenv("PLANE_WORKSPACE_SLUG", "acme")
    return wire


@pytest.fixture
def plane(wire):
    return get_plane_client_context().client


def test_a_get_builds_a_v1_url_with_a_trailing_slash_and_the_key(wire, plane):
    assert plane.get("workspaces/acme/projects/p1/summary", {"a": "b"}) == {"ok": True}

    (call,) = wire.sent
    assert call["method"] == "GET"
    assert call["url"] == f"{BASE}/api/v1/workspaces/acme/projects/p1/summary/"
    assert call["headers"]["X-Api-Key"] == "env-key"
    assert call["params"] == {"a": "b"}
    assert call["timeout"] == REQUEST_TIMEOUT


def test_a_post_sends_the_body(wire, plane):
    plane.post("workspaces/acme/projects/p1/members", {"member": "u1"})

    (call,) = wire.sent
    assert call["method"] == "POST"
    assert call["url"] == f"{BASE}/api/v1/workspaces/acme/projects/p1/members/"
    assert call["json"] == {"member": "u1"}
    assert call["headers"]["X-Api-Key"] == "env-key"


def test_a_patch_sends_the_body(wire, plane):
    plane.patch("workspaces/acme/projects/p1/members/m1", {"role": 15})

    (call,) = wire.sent
    assert call["method"] == "PATCH"
    assert call["url"] == f"{BASE}/api/v1/workspaces/acme/projects/p1/members/m1/"
    assert call["json"] == {"role": 15}
    assert call["headers"]["X-Api-Key"] == "env-key"


def test_a_delete_sends_a_delete_and_returns_nothing(wire, plane):
    wire.answers.append(_answer(204))

    answer = plane.delete("workspaces/acme/projects/p1/members/m1")

    assert answer is None
    (call,) = wire.sent
    assert call["method"] == "DELETE"
    assert call["url"] == f"{BASE}/api/v1/workspaces/acme/projects/p1/members/m1/"
    assert call["headers"]["X-Api-Key"] == "env-key"


def test_a_route_outside_a_workspace_is_reached_the_same_way(wire, plane):
    plane.get("users/me")

    assert wire.sent[0]["url"] == f"{BASE}/api/v1/users/me/"


def test_a_leading_or_trailing_slash_on_the_endpoint_is_normalised(wire, plane):
    plane.get("/workspaces/acme/projects/")

    assert wire.sent[0]["url"] == f"{BASE}/api/v1/workspaces/acme/projects/"


def test_a_token_connections_calls_carry_the_tokens_key(wire, monkeypatch):
    monkeypatch.setattr(
        client_module,
        "get_access_token",
        lambda: _token(key="key-from-request", auth_method="api_key_header", workspace_slug="acme"),
    )

    get_plane_client_context().client.get("workspaces/acme/projects")

    assert wire.sent[0]["headers"]["X-Api-Key"] == "key-from-request"


@pytest.mark.parametrize(
    "endpoint",
    [
        "workspaces/acme/../other/projects",
        "workspaces/acme/projects/p?x=1",
        "workspaces/acme/projects/p#f",
        "workspaces/acme/%2e%2e/x",
        "workspaces/acme/a b",
    ],
)
def test_a_path_that_could_address_something_else_is_refused_before_it_is_sent(endpoint, wire, plane):
    for call in (plane.get, plane.post, plane.patch, plane.delete, plane.redirect_target):
        with pytest.raises(ValueError, match="unsafe API path"):
            call(endpoint)

    assert not wire.sent


# --- what it makes of the answer ----------------------------------------------


def test_a_json_answer_is_parsed(wire, plane):
    wire.answers.append(_answer(200, [{"id": "s1"}]))

    assert plane.get("workspaces/acme/projects/p1/states") == [{"id": "s1"}]


@pytest.mark.parametrize("answer", [_answer(204), _answer(200)], ids=["no-content", "empty-body"])
def test_an_answer_with_no_body_is_none(answer, wire, plane):
    wire.answers.append(answer)

    assert plane.post("workspaces/acme/projects/p1/archive") is None


def test_an_answer_that_is_not_json_is_its_text(wire, plane):
    wire.answers.append(_answer(200, "pong", content_type="text/plain"))

    assert plane.get("workspaces/acme/ping") == "pong"


def test_a_refusal_raises_with_the_status_and_what_plane_said(wire, plane):
    wire.answers.append(_answer(400, {"name": ["This field is required."]}))

    with pytest.raises(HttpError) as refused:
        plane.post("workspaces/acme/projects", {})

    assert refused.value.status_code == 400
    assert refused.value.response == {"name": ["This field is required."]}
    assert str(refused.value) == "HTTP 400: Bad Request: name: This field is required."


@pytest.mark.parametrize(
    ("body", "said"),
    [
        ({"detail": "Not found."}, "HTTP 404: Not Found: Not found."),
        ({"error": "The project is archived"}, "HTTP 404: Not Found: The project is archived"),
        ({"error": ["one", "two"]}, "HTTP 404: Not Found: one; two"),
        ({"name": "taken", "color": ["bad", "worse"]}, "HTTP 404: Not Found: name: taken; color: bad, worse"),
        ("<html>gone</html>", "HTTP 404: Not Found: <html>gone</html>"),
        (None, "HTTP 404: Not Found"),
    ],
    ids=["detail", "error", "error-list", "fields", "text", "nothing"],
)
def test_the_refusal_message_carries_the_reason_whatever_shape_it_came_in(body, said, wire, plane):
    content_type = "text/html" if isinstance(body, str) else "application/json"
    wire.answers.append(_answer(404, body, content_type=content_type))

    with pytest.raises(HttpError) as refused:
        plane.get("workspaces/acme/projects/p1")

    assert str(refused.value) == said


class _Redirecting(requests.adapters.BaseAdapter):
    """Answers every request with a redirect to another host, and keeps what it was sent."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[requests.PreparedRequest] = []

    def send(self, request, **kwargs):
        self.seen.append(request)
        response = _answer(302, headers={"Location": "http://other.invalid/api/v1/elsewhere/"})
        response.url = request.url
        response.request = request
        return response

    def close(self) -> None:
        pass


@pytest.mark.parametrize("method", ["get", "post", "patch", "delete"])
def test_the_api_key_does_not_follow_a_redirect(method):
    """requests keeps a custom header across hosts, so a followed redirect would hand the key over."""
    plane = PlaneAPI(BASE, "the-key")
    adapter = _Redirecting()
    plane.session.mount("http://", adapter)

    with pytest.raises(HttpError, match="redirect, which is not followed") as refused:
        getattr(plane, method)("workspaces/acme/projects")

    assert refused.value.status_code == 302
    assert [request.url for request in adapter.seen] == [f"{BASE}/api/v1/workspaces/acme/projects/"]


def test_a_file_route_redirect_is_read_from_a_real_session_without_being_followed():
    """The wire fixture replaces Session.request, so it cannot show what the session does with a redirect."""
    plane = PlaneAPI(BASE, "the-key")
    adapter = _Redirecting()
    plane.session.mount("http://", adapter)

    target = plane.redirect_target("workspaces/acme/projects/p1/work-items/w1/attachments/a1")

    assert target == "http://other.invalid/api/v1/elsewhere/"
    assert len(adapter.seen) == 1


@pytest.mark.parametrize("key", ["the-key\n", "  the-key  "])
def test_whitespace_around_the_api_key_is_dropped(key):
    assert PlaneAPI(BASE, key).api_key == "the-key"


@pytest.mark.parametrize("key", ["zq\nxv", "zq xv", "zq\txv", "zq\u00e9xv", "zq\x00xv"])
def test_an_api_key_that_cannot_be_a_header_is_refused_without_quoting_it(key):
    """The HTTP library's own refusal quotes the header value, and that text is logged."""
    with pytest.raises(ConfigurationError) as refused:
        PlaneAPI(BASE, key)

    assert "zq" not in str(refused.value)
    assert "xv" not in str(refused.value)


def test_a_redirect_is_reported_and_not_followed(wire, plane):
    wire.answers.append(_answer(302, headers={"Location": "http://storage.invalid/signed"}))

    target = plane.redirect_target("workspaces/acme/projects/p1/work-items/w1/attachments/a1")

    assert target == "http://storage.invalid/signed"
    (call,) = wire.sent
    assert call["method"] == "GET"
    assert call["allow_redirects"] is False
    assert call["headers"]["X-Api-Key"] == "env-key"


def test_a_file_route_that_does_not_redirect_is_handled_like_any_other_answer(wire, plane):
    wire.answers.append(_answer(404, {"error": "Attachment not found"}))

    with pytest.raises(HttpError) as refused:
        plane.redirect_target("workspaces/acme/projects/p1/work-items/w1/attachments/a1")

    assert refused.value.status_code == 404


def test_a_client_is_not_built_without_a_key():
    with pytest.raises(ConfigurationError, match="No Plane API key"):
        PlaneAPI(base_url=BASE, api_key="")
