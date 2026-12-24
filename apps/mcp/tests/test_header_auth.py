# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Authenticating an HTTP request by the Plane API key it carries.

The Plane instance is replaced with an in-process httpx transport, so nothing
here touches the network.
"""

from __future__ import annotations

import httpx
import pytest

import plane_mcp.auth.plane_header_auth_provider as provider_module
from plane_mcp.auth import KeyCheck, PlaneHeaderAuthProvider, is_workspace_slug


@pytest.fixture
def plane(monkeypatch):
    """A fake Plane instance. `plane.requests` records what reached it.

    Set `plane.status` to change the answer, or `plane.error` to make the
    connection fail.
    """

    class FakePlane:
        status = 200
        error: Exception | None = None

        def __init__(self):
            self.requests: list[httpx.Request] = []

        def handle(self, request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            if self.error:
                raise self.error
            return httpx.Response(self.status, json={"id": "u1"})

    fake = FakePlane()
    real_client = httpx.AsyncClient

    def client(*args, **kwargs):
        return real_client(*args, transport=httpx.MockTransport(fake.handle), **kwargs)

    monkeypatch.setattr(provider_module.httpx, "AsyncClient", client)
    return fake


@pytest.fixture
def headers(monkeypatch):
    """Set the headers the current HTTP request carries."""
    current = {"x-workspace-slug": "acme"}
    monkeypatch.setattr(provider_module, "get_http_headers", lambda *a, **kw: current)
    return current


@pytest.fixture(autouse=True)
def base_url(monkeypatch):
    monkeypatch.setenv("PLANE_BASE_URL", "http://plane.invalid")
    monkeypatch.delenv("PLANE_INTERNAL_BASE_URL", raising=False)


@pytest.fixture
def provider():
    return PlaneHeaderAuthProvider(required_scopes=["read", "write"])


@pytest.mark.anyio
async def test_a_valid_key_and_slug_yield_an_access_token(provider, plane, headers):
    token = await provider.verify_token("key-1")

    assert token is not None
    assert token.token == "key-1"
    assert token.scopes == ["read", "write"]
    assert token.claims == {"auth_method": "api_key_header", "workspace_slug": "acme"}
    assert token.expires_at is not None


@pytest.mark.anyio
@pytest.mark.parametrize("empty", ["", None])
async def test_a_missing_token_is_refused_without_asking_plane(provider, plane, headers, empty):
    assert await provider.verify_token(empty) is None
    assert plane.requests == []


@pytest.mark.anyio
async def test_a_missing_workspace_header_is_refused_without_asking_plane(provider, plane, headers):
    del headers["x-workspace-slug"]

    assert await provider.verify_token("key-1") is None
    assert plane.requests == []


@pytest.mark.anyio
async def test_an_empty_workspace_header_is_refused(provider, plane, headers):
    headers["x-workspace-slug"] = ""

    assert await provider.verify_token("key-1") is None
    assert plane.requests == []


@pytest.mark.anyio
@pytest.mark.parametrize("status", [401, 403, 404, 429, 500])
async def test_a_key_plane_does_not_accept_is_refused(provider, plane, headers, status):
    plane.status = status

    assert await provider.verify_token("key-1") is None
    assert len(plane.requests) == 1


@pytest.mark.anyio
async def test_a_failed_request_to_plane_is_refused_not_raised(provider, plane, headers):
    plane.error = httpx.ConnectError("unreachable")

    assert await provider.verify_token("key-1") is None


@pytest.mark.anyio
async def test_a_timeout_talking_to_plane_is_refused_not_raised(provider, plane, headers):
    plane.error = httpx.ReadTimeout("slow")

    assert await provider.verify_token("key-1") is None


@pytest.mark.anyio
async def test_there_is_nothing_to_check_outside_an_http_request(provider, plane, monkeypatch):
    def no_request(*args, **kwargs):
        raise RuntimeError("no active HTTP request")

    monkeypatch.setattr(provider_module, "get_http_headers", no_request)

    assert await provider.verify_token("key-1") is None
    assert plane.requests == []


@pytest.mark.anyio
async def test_the_key_is_validated_against_users_me_with_the_api_key_header(provider, plane, headers):
    await provider.verify_token("key-1")

    (request,) = plane.requests
    assert request.method == "GET"
    assert str(request.url) == "http://plane.invalid/api/v1/users/me/"
    assert request.headers["x-api-key"] == "key-1"


@pytest.mark.anyio
async def test_the_key_is_not_sent_as_a_bearer_token_to_plane(provider, plane, headers):
    await provider.verify_token("key-1")

    assert "authorization" not in plane.requests[0].headers


@pytest.mark.anyio
async def test_the_internal_url_is_preferred_for_validation(provider, plane, headers, monkeypatch):
    monkeypatch.setenv("PLANE_INTERNAL_BASE_URL", "http://api:8000/")

    await provider.verify_token("key-1")

    assert str(plane.requests[0].url) == "http://api:8000/api/v1/users/me/"


@pytest.mark.anyio
async def test_a_trailing_slash_on_the_base_url_does_not_double_up(provider, plane, headers, monkeypatch):
    monkeypatch.setenv("PLANE_BASE_URL", "http://plane.invalid/")

    await provider.verify_token("key-1")

    assert str(plane.requests[0].url) == "http://plane.invalid/api/v1/users/me/"


@pytest.mark.anyio
async def test_the_workspace_claim_comes_from_the_request_header(provider, plane, headers):
    headers["x-workspace-slug"] = "another-workspace"

    token = await provider.verify_token("key-1")

    assert token.claims["workspace_slug"] == "another-workspace"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("status", "verdict"),
    [(200, KeyCheck.VALID), (401, KeyCheck.INVALID), (403, KeyCheck.INVALID)]
    + [(status, KeyCheck.UNAVAILABLE) for status in (404, 429, 500, 502, 503)],
)
async def test_only_a_401_or_403_is_plane_rejecting_the_key(provider, plane, status, verdict):
    """A throttled or failing Plane has said nothing about the key."""
    plane.status = status

    assert await provider.check_api_key("key-1") is verdict


@pytest.mark.anyio
@pytest.mark.parametrize("error", [httpx.ConnectError("unreachable"), httpx.ReadTimeout("slow")])
async def test_a_plane_that_cannot_be_reached_has_not_rejected_the_key(provider, plane, error):
    plane.error = error

    assert await provider.check_api_key("key-1") is KeyCheck.UNAVAILABLE


@pytest.mark.anyio
async def test_a_valid_key_is_checked_with_plane_once_per_window(provider, plane, headers, monkeypatch):
    """Each check spends one of the key's API requests, so it must not happen per MCP request."""
    clock = [1000.0]
    monkeypatch.setattr(provider_module.time, "monotonic", lambda: clock[0])

    for _ in range(5):
        assert await provider.verify_token("key-1") is not None
    assert len(plane.requests) == 1

    clock[0] += provider_module.VALID_FOR_SECONDS + 1
    assert await provider.verify_token("key-1") is not None
    assert len(plane.requests) == 2


@pytest.mark.anyio
async def test_one_key_being_valid_says_nothing_about_another(provider, plane, headers):
    assert await provider.verify_token("key-1") is not None
    plane.status = 401

    assert await provider.verify_token("key-2") is None
    assert await provider.verify_token("key-1") is not None
    assert len(plane.requests) == 2


@pytest.mark.anyio
async def test_a_rejected_key_is_reconsidered_sooner_than_an_accepted_one(provider, plane, headers, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(provider_module.time, "monotonic", lambda: clock[0])
    plane.status = 401
    assert await provider.verify_token("key-1") is None

    plane.status = 200
    assert await provider.verify_token("key-1") is None  # still remembered
    clock[0] += provider_module.INVALID_FOR_SECONDS + 1
    assert await provider.verify_token("key-1") is not None


@pytest.mark.anyio
async def test_an_unanswered_check_is_not_remembered(provider, plane, headers):
    plane.status = 503
    assert await provider.verify_token("key-1") is None

    plane.status = 200
    assert await provider.verify_token("key-1") is not None


@pytest.mark.anyio
async def test_the_key_itself_is_not_what_is_remembered(provider, plane, headers):
    await provider.verify_token("key-1")

    assert "key-1" not in str(provider._checked)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "slug", ["acme/../other", "../../x", "a/b", "a?x=1", "a#f", "%2e%2e", "a b", "ümlaut", "a" * 49]
)
async def test_a_slug_that_is_not_a_slug_is_refused_without_asking_plane(provider, plane, headers, slug):
    """The slug becomes a path segment: one that reads as a path addresses another workspace."""
    headers["x-workspace-slug"] = slug

    assert await provider.verify_token("key-1") is None
    assert plane.requests == []


@pytest.mark.parametrize("slug", ["acme", "my-team", "team_2", "A1", "a" * 48])
def test_what_plane_accepts_as_a_slug_is_accepted(slug):
    assert is_workspace_slug(slug)
