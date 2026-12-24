# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Every action's request, checked against the routes Plane's public API serves.

The stand-in client proves a tool sends the request it means to. It cannot prove
the route exists on this API: a tool calling one that is not mounted passes every
other test and answers 404 in use. This runs each action through the real client,
records the request it would send, and checks it against the URL patterns the API
mounts.

Nothing here touches the network: `requests.Session.request` is replaced for the
whole of each test, and the socket layer refuses to connect.
"""

from __future__ import annotations

import json
import os
import socket

import pytest
import requests

from plane_mcp.attachments import FetchedResponse
from plane_mcp.tools import workitem_attachment

from ._routes import URLS_DIR, api_routes, refusal
from ._samples import ATTACHMENT_ID, BODY, STORAGE_URL, call_args, cases

if not URLS_DIR.is_dir():
    if os.getenv("CI"):
        # A skip here would turn the whole check off without anyone noticing.
        raise RuntimeError(f"the API's URL patterns are not checked out at {URLS_DIR}")
    pytest.skip(f"the API's URL patterns are not checked out at {URLS_DIR}", allow_module_level=True)

BASE = "http://plane.invalid"


def _response(status: int, body, headers: dict[str, str] | None = None) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response.headers["Content-Type"] = "application/json"
    response.headers.update(headers or {})
    response._content = json.dumps(body).encode()
    return response


def _answer(method: str, url: str) -> requests.Response:
    """The reply to one request. Mostly the permissive body; a few routes need more to get past their first call."""
    path = url.split("?", 1)[0]
    if method == "PATCH" and path.endswith(f"/attachments/{ATTACHMENT_ID}/"):
        return _response(204, None)
    if "/attachments/" in path and path.endswith("/") and method == "GET":
        if path.rstrip("/").rsplit("/", 1)[-1] != "attachments":
            # The download route answers with a redirect to the signed URL.
            return _response(302, {}, {"Location": STORAGE_URL})
        return _response(200, [{**BODY, "id": ATTACHMENT_ID}])
    return _response(200, BODY)


@pytest.fixture
def requests_sent(monkeypatch):
    """Every (method, url) the client sends, with the network replaced for the whole test."""
    sent: list[tuple[str, str]] = []

    def request(self, method, url, *args, **kwargs):
        sent.append((str(method).upper(), str(url)))
        return _answer(str(method).upper(), str(url))

    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to open a network connection")

    monkeypatch.setattr(requests.Session, "request", request)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    return sent


@pytest.fixture(autouse=True)
def _environment(monkeypatch):
    monkeypatch.delenv("PLANE_INTERNAL_BASE_URL", raising=False)
    monkeypatch.setenv("PLANE_BASE_URL", BASE)
    monkeypatch.setenv("PLANE_API_KEY", "test-key")
    monkeypatch.setenv("PLANE_WORKSPACE_SLUG", "acme")
    for var in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        monkeypatch.delenv(var, raising=False)


@pytest.fixture(scope="module")
def routes():
    return api_routes()


@pytest.fixture(autouse=True)
def _upload_fetch(monkeypatch):
    """`upload_from_url` fetches a caller-supplied address; answer it without I/O."""

    def fetch(url, max_bytes):
        return FetchedResponse(
            status_code=200,
            headers=requests.structures.CaseInsensitiveDict({"Content-Type": "image/png"}),
            content=b"\x89PNG\r\n\x1a\n",
        )

    monkeypatch.setattr(workitem_attachment, "fetch_validated_get", fetch)


def pytest_generate_tests(metafunc):
    if {"mod", "action"} <= set(metafunc.fixturenames):
        from plane_mcp.tools.registry import RESOURCES

        metafunc.parametrize(("mod", "action"), list(cases(RESOURCES)))


def _call_through_the_real_client(mod, action, registered):
    tool = registered[mod.NAME]
    try:
        tool.fn(**call_args(mod, action, tool, real_ids=True))
    except Exception:  # noqa: BLE001 -- the shape of the answer is not what is checked here
        pass


def _api_requests(sent):
    return [(method, url) for method, url in sent if url.startswith(f"{BASE}/api/")]


def test_every_request_an_action_sends_is_served(mod, action, registered, routes, requests_sent):
    _call_through_the_real_client(mod, action, registered)

    api = _api_requests(requests_sent)
    for method, url in api:
        problem = refusal(routes, method, url)
        assert problem is None, f"{mod.NAME}.{action.name}: {problem}"

    assert api, f"{mod.NAME}.{action.name} sent no request to {BASE}/api/ (sent {requests_sent})"


# Actions that send more than one request. Pinned so the permissive answer above cannot
# quietly stop carrying them past their first call, which would leave later routes unchecked.
API_REQUESTS_SENT: dict[tuple[str, str], int] = {
    ("cycle", "archive"): 3,  # read the cycle, end it, archive it
    ("workitem", "manage_assignee"): 2,  # read the current set, write it back
    ("workitem", "manage_label"): 2,
    ("workitem", "read_description_image"): 2,  # the work item, then the asset
    ("workitem_attachment", "read"): 2,  # the list, then the signed link
    ("workitem_attachment", "download_url"): 2,
    ("workitem_attachment", "upload_from_url"): 2,  # create the record, then mark it uploaded
}


@pytest.mark.parametrize(("tool_action", "count"), sorted(API_REQUESTS_SENT.items()), ids=lambda v: str(v))
def test_a_multi_step_action_gets_past_its_first_request(
    tool_action, count, registered, resource_modules, requests_sent
):
    mod = next(m for m in resource_modules if m.NAME == tool_action[0])
    action = next(a for a in mod.ACTIONS if a.name == tool_action[1])

    _call_through_the_real_client(mod, action, registered)

    assert len(_api_requests(requests_sent)) == count, requests_sent


def test_a_request_to_another_host_is_recorded_and_not_sent(requests_sent):
    """The storage links reach the same stand-in, so no test can leave the machine."""
    response = requests.get("http://elsewhere.invalid/file", timeout=1)

    assert requests_sent == [("GET", "http://elsewhere.invalid/file")]
    assert response.status_code == 200


def test_opening_a_connection_fails_loudly(requests_sent):
    with pytest.raises(AssertionError, match="network connection"):
        socket.create_connection(("elsewhere.invalid", 80), timeout=1)


# --- the checker itself ------------------------------------------------------------------

ID = "0b1f6d1e-6f0e-4f0a-9d63-2f3c1f6f2a11"


@pytest.mark.parametrize(
    ("method", "path", "served"),
    [
        ("GET", f"/api/v1/workspaces/acme/projects/{ID}/work-items/", True),
        ("GET", f"/api/v1/workspaces/acme/projects/{ID}/work-items/{ID}/", True),
        ("PATCH", f"/api/v1/workspaces/acme/projects/{ID}/work-items/{ID}/", True),
        ("POST", f"/api/v1/workspaces/acme/projects/{ID}/work-items/{ID}/relations/", True),
        ("GET", "/api/v1/workspaces/acme/work-items/", False),
        ("GET", f"/api/v1/workspaces/acme/projects/{ID}/estimates/", False),
        ("DELETE", f"/api/v1/workspaces/acme/projects/{ID}/work-items/{ID}/relations/", False),
        ("GET", "/api/v2/workspaces/acme/projects/", False),
        ("GET", f"/api/v1/workspaces/acme/projects/{ID}/work-items", False),
    ],
    ids=[
        "known-good-list",
        "known-good-detail",
        "known-good-patch",
        "known-good-relation-create",
        "unmounted-path",
        "unmounted-estimates",
        "method-not-allowed",
        "other-api-version",
        "no-trailing-slash",
    ],
)
def test_the_route_checker_agrees_with_what_the_api_mounts(method, path, served, routes):
    problem = refusal(routes, method, f"{BASE}{path}?per_page=5")

    assert (problem is None) is served, problem


@pytest.mark.parametrize(
    ("method", "path", "expected"),
    [
        ("GET", "/api/v1/workspaces/acme/work-items/", "(404)"),
        ("GET", f"/api/v1/workspaces/acme/projects/{ID}/estimates/", "(404)"),
        ("DELETE", f"/api/v1/workspaces/acme/projects/{ID}/work-items/{ID}/relations/", "(405)"),
        ("GET", "/api/v2/workspaces/acme/projects/", "outside /api/v1/"),
    ],
    ids=["unmounted-path", "unmounted-estimates", "method-not-allowed", "other-api-version"],
)
def test_the_route_checker_says_why_it_refused(method, path, expected, routes):
    assert expected in refusal(routes, method, f"{BASE}{path}")


def test_a_malformed_id_does_not_match_a_uuid_route(routes):
    assert refusal(routes, "GET", f"{BASE}/api/v1/workspaces/acme/projects/not-a-uuid/work-items/")


def test_the_mounted_routes_are_read(routes):
    assert len(routes) > 50


HOSTILE = "../../evil?x=1#f"


def test_no_argument_can_redirect_a_request(mod, action, registered, requests_sent):
    """An argument is data: whatever it holds, it must not change which path is called.

    Each string argument in turn is given a value that reads as a path, a query and
    a fragment. The call is either refused or sends that value somewhere other than
    the URL path (query values and bodies travel separately from the path).
    """
    from plane_mcp.middleware import ValidateActionArguments

    tool = registered[mod.NAME]
    rejection = ValidateActionArguments().rejection
    baseline = call_args(mod, action, tool, real_ids=True)

    for name, value in baseline.items():
        if name == "action" or not isinstance(value, (str, list)):
            continue
        arguments = {**baseline, name: [HOSTILE] if isinstance(value, list) else HOSTILE}
        requests_sent.clear()
        if rejection(mod.NAME, arguments) is None:
            try:
                result = tool.fn(**arguments)
            except Exception:  # noqa: BLE001 -- only where the requests went is checked here
                result = None
            if isinstance(result, str) and result.startswith("Error:"):
                continue
        reached = [url for _, url in requests_sent if "evil" in url]
        assert not reached, f"{mod.NAME}.{action.name}: {name} reached the request path: {reached}"
