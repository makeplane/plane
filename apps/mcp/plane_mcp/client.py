# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The HTTP client every tool uses to call Plane's public API.

The tools talk to `/api/v1/` directly. There is no SDK between them and the API,
so a route, a query parameter or a body field is spelled in the tool that sends
it, and an answer is the JSON Plane sent.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any, NamedTuple

import requests
from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.dependencies import get_access_token

from plane_mcp.config import ConfigurationError, plane_base_url

API_PREFIX = "/api/v1"

# Seconds to wait for Plane to answer one request.
REQUEST_TIMEOUT = 30.0

_REDIRECTS = (301, 302, 303, 307, 308)
_REDIRECTED = (
    "Plane answered with a redirect, which is not followed: the API key is only sent to the address the "
    "server was configured with. PLANE_BASE_URL (or PLANE_INTERNAL_BASE_URL) must be the address Plane is "
    "served at, with https if it uses it"
)


class HttpError(Exception):
    """Plane answered a request with a status outside 2xx.

    `response` is the parsed body when it was JSON, else its text. The message
    carries what Plane said was wrong, since that is what a caller acts on.
    """

    def __init__(self, message: str, status_code: int, response: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response = response

    def __str__(self) -> str:
        base = super().__str__()
        detail = _detail(self.response)
        return f"{base}: {detail}" if detail and detail not in base else base

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(message={super().__str__()!r}, "
            f"status_code={self.status_code!r}, response={self.response!r})"
        )


def _detail(payload: Any) -> str | None:
    """What an error body says went wrong, as one line.

    Plane answers `{"detail": ...}`, `{"error": ...}`, a field-to-messages map
    such as `{"name": ["This field is required."]}`, or plain text.
    """
    if payload is None:
        return None
    if isinstance(payload, dict):
        for key in ("detail", "error", "message"):
            value = payload.get(key)
            if value is not None:
                return "; ".join(str(item) for item in value) if isinstance(value, list) else str(value)
        parts = []
        for field, problems in payload.items():
            if isinstance(problems, list):
                parts.append(f"{field}: {', '.join(str(problem) for problem in problems)}")
            elif isinstance(problems, str):
                parts.append(f"{field}: {problems}")
        if parts:
            return "; ".join(parts)
    return str(payload).strip() or None


def _path(endpoint: str) -> str:
    """`endpoint`, refused when it could address something other than what it spells.

    The slug and ids in it are checked where they arrive; this is the last line,
    since a path is joined to the base URL unescaped.
    """
    if ".." in endpoint or any(char in endpoint for char in "?#%\\") or any(char.isspace() for char in endpoint):
        raise ValueError(f"Refusing to call an unsafe API path: {endpoint!r}")
    return endpoint


class _NoRedirects(requests.Session):
    """A session that hands a redirect back as the answer and never follows it.

    Following one would carry the API key to whatever address the answer named
    (requests keeps a custom header across hosts), and would resend a redirected
    write as a GET.
    """

    def get_redirect_target(self, resp: requests.Response) -> None:
        return None


class PlaneAPI:
    """Plane's public API for one API key.

    `endpoint` is the path below `/api/v1/`, such as
    `workspaces/acme/projects/<id>/states`. A 2xx answer comes back as parsed
    JSON (None when there is no body); anything else raises HttpError.
    """

    def __init__(self, base_url: str, api_key: str, timeout: float = REQUEST_TIMEOUT) -> None:
        api_key = (api_key or "").strip()
        if not api_key:
            raise ConfigurationError(
                "No Plane API key: send one as 'Authorization: Bearer <key>', or set PLANE_API_KEY for stdio."
            )
        if not api_key.isascii() or not api_key.isprintable() or " " in api_key:
            # Refused here, without the value: the HTTP library's own complaint about a
            # header it cannot send quotes the header, and that complaint is logged.
            raise ConfigurationError(
                "The Plane API key contains a space, a line break or another character that cannot be "
                "sent in a header. Copy the key again."
            )
        self.base_url = base_url.rstrip("/") + API_PREFIX
        self.api_key = api_key
        self.timeout = timeout
        self.session = _NoRedirects()

    def get(self, endpoint: str, params: Mapping[str, Any] | None = None) -> Any:
        return self._handle(self._send("GET", endpoint, params=params))

    def post(self, endpoint: str, data: Any = None, params: Mapping[str, Any] | None = None) -> Any:
        return self._handle(self._send("POST", endpoint, params=params, json=data))

    def patch(self, endpoint: str, data: Any = None) -> Any:
        return self._handle(self._send("PATCH", endpoint, json=data))

    def delete(self, endpoint: str) -> None:
        self._handle(self._send("DELETE", endpoint))

    def redirect_target(self, endpoint: str) -> Any:
        """Where a GET of `endpoint` redirects to, without following it.

        A file route answers with a redirect to a signed storage link; this hands
        back that link. An answer that is not a redirect is treated as any other.
        """
        response = self._send("GET", endpoint, allow_redirects=False)
        if response.status_code in _REDIRECTS and (location := response.headers.get("Location")):
            return location
        return self._handle(response)

    def url(self, endpoint: str) -> str:
        endpoint = _path(endpoint).strip("/")
        return f"{self.base_url}/{endpoint}/" if endpoint else f"{self.base_url}/"

    def _send(self, method: str, endpoint: str, **kwargs: Any) -> requests.Response:
        headers = {"Content-Type": "application/json", "X-Api-Key": self.api_key}
        return self.session.request(method, self.url(endpoint), headers=headers, timeout=self.timeout, **kwargs)

    @staticmethod
    def _handle(response: requests.Response) -> Any:
        status = response.status_code
        if 200 <= status < 300:
            if status == 204 or not response.content:
                return None
            if "application/json" in response.headers.get("content-type", "").lower():
                return response.json()
            return response.text
        if status in _REDIRECTS:
            raise HttpError(f"HTTP {status}: {_REDIRECTED}", status)
        try:
            payload = response.json()
        except ValueError:
            payload = response.text
        raise HttpError(f"HTTP {status}: {response.reason}", status, payload)


class PlaneClientContext(NamedTuple):
    """The API client for a call, and the workspace the call is bound to."""

    client: PlaneAPI
    workspace_slug: str


def _workspace_slug(token: AccessToken | None) -> str:
    """The slug a connection is bound to: its token's claim, else the environment."""
    if token:
        return token.claims.get("workspace_slug", "")
    return os.getenv("PLANE_WORKSPACE_SLUG", "")


def _connected_via(token: AccessToken | None) -> str:
    """How a connection authenticated: its token's claim, else the environment."""
    if token:
        return token.claims.get("auth_method", "api_key_header")
    return "environment"


def current_workspace() -> dict[str, Any]:
    """The workspace this connection is bound to, as far as its credentials say."""
    token = get_access_token()
    return {
        "slug": _workspace_slug(token),
        "connected_via": _connected_via(token),
    }


def get_plane_client_context() -> PlaneClientContext:
    """A PlaneAPI for the current call, with the workspace it is bound to.

    Plane's public API authenticates with an API key only, so there is one
    credential either way:

    1. streamable HTTP -- the key the request carried, checked by
       PlaneHeaderAuthProvider, with the slug from its X-Workspace-Slug header;
    2. stdio -- PLANE_API_KEY and PLANE_WORKSPACE_SLUG from the environment.
    """
    token: AccessToken | None = get_access_token()
    api_key = token.token if token else os.getenv("PLANE_API_KEY", "")
    client = PlaneAPI(base_url=plane_base_url(), api_key=api_key)
    return PlaneClientContext(client=client, workspace_slug=_workspace_slug(token))
