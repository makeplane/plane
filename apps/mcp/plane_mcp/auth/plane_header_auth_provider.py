# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Authenticate a streamable-HTTP request by the Plane API key it carries.

The client sends its key as `Authorization: Bearer <key>` and names the
workspace in `X-Workspace-Slug`. The key is checked against the Plane instance
itself, so this server stores no credentials and has nothing to keep in sync.
"""

import asyncio
import hashlib
import json
import re
import time
from enum import Enum

import httpx
from fastmcp.server.auth import TokenVerifier
from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.dependencies import get_http_headers
from fastmcp.utilities.logging import get_logger
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from plane_mcp.config import header_safe, plane_base_url

logger = get_logger(__name__)

WORKSPACE_HEADER = "x-workspace-slug"
API_KEY_AUTH = "api_key_header"

# What Plane accepts as a workspace slug. The slug becomes a URL path segment on
# every call, so anything else ("acme/../other", "a?b") would address a different
# resource than the one the caller named.
WORKSPACE_SLUG = re.compile(r"[-\w]{1,48}", re.ASCII)

# How long an answer from Plane is reused. Every call a tool makes is authenticated
# by Plane again, so a key revoked inside this window still cannot read or write.
VALID_FOR_SECONDS = 60
INVALID_FOR_SECONDS = 10
MAX_REMEMBERED_KEYS = 2048

# Seconds a client is asked to wait before retrying when Plane could not answer.
RETRY_AFTER_SECONDS = 5


class KeyCheck(Enum):
    VALID = "valid"
    INVALID = "invalid"
    # Plane did not say either way: it was unreachable, throttling, or failing.
    UNAVAILABLE = "unavailable"


def is_workspace_slug(value: str) -> bool:
    return bool(WORKSPACE_SLUG.fullmatch(value))


class PlaneHeaderAuthProvider(TokenVerifier):
    def __init__(self, required_scopes: list[str] | None = None, timeout_seconds: int = 10):
        super().__init__(required_scopes=required_scopes)
        self.timeout_seconds = timeout_seconds
        # sha256(key) -> (answer, monotonic time it stops being reused)
        self._checked: dict[str, tuple[KeyCheck, float]] = {}
        # sha256(key) -> the question to Plane that is still open for it
        self._asking: dict[str, asyncio.Future[KeyCheck]] = {}

    async def check_api_key(self, token: str) -> KeyCheck:
        """Whether Plane accepts this key, asking it at most once per window.

        Without the cache every MCP request would spend one of the key's API
        requests (60 a minute by default) on validation alone. Requests that
        arrive together for one key share a single question to Plane.

        The key is taken without surrounding whitespace, and one that could not
        be sent as a header is rejected here: Plane cannot have issued it.
        """
        key = header_safe(token)
        if key is None:
            return KeyCheck.INVALID
        # A name for this key in the two in-memory maps below, so they hold no keys.
        # It is never stored or compared as a credential: Plane alone decides that.
        digest = hashlib.sha256(key.encode()).hexdigest()
        now = time.monotonic()
        remembered = self._checked.get(digest)
        if remembered and remembered[1] > now:
            return remembered[0]

        asking = self._asking.get(digest)
        if asking is None:
            asking = asyncio.ensure_future(self._ask_plane(key))
            self._asking[digest] = asking
            asking.add_done_callback(lambda _: self._asking.pop(digest, None))
        # Shielded: one caller going away must not cancel the answer the others wait for.
        answer = await asyncio.shield(asking)
        if answer is KeyCheck.UNAVAILABLE:
            return answer
        if digest not in self._checked and len(self._checked) >= MAX_REMEMBERED_KEYS:
            self._make_room(now)
        lifetime = VALID_FOR_SECONDS if answer is KeyCheck.VALID else INVALID_FOR_SECONDS
        self._checked[digest] = (answer, now + lifetime)
        return answer

    def _make_room(self, now: float) -> None:
        """Forget answers, the least useful first, when no more can be remembered.

        Lapsed answers go, then rejected keys: remembering those only saves a
        request, and a flood of made-up keys must not push out the working ones.
        Only then the accepted keys nearest to lapsing.
        """
        self._checked = {key: entry for key, entry in self._checked.items() if entry[1] > now}
        if len(self._checked) < MAX_REMEMBERED_KEYS:
            return
        self._checked = {key: entry for key, entry in self._checked.items() if entry[0] is KeyCheck.VALID}
        if len(self._checked) < MAX_REMEMBERED_KEYS:
            return
        longest_lived = sorted(self._checked.items(), key=lambda item: item[1][1], reverse=True)
        self._checked = dict(longest_lived[: MAX_REMEMBERED_KEYS // 2])

    async def _ask_plane(self, token: str) -> KeyCheck:
        user_url = f"{plane_base_url()}/api/v1/users/me/"
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.get(
                    user_url,
                    headers={
                        "x-api-key": token,
                        "Content-Type": "application/json",
                    },
                )
        except httpx.HTTPError as e:
            # The kind of failure, not its text: the text can quote what was sent.
            logger.warning(
                "Could not reach Plane at %s to check an API key (%s). If that address is not reachable "
                "from where this server runs (a container cannot reach the host's localhost), set "
                "PLANE_INTERNAL_BASE_URL.",
                plane_base_url(),
                type(e).__name__,
            )
            return KeyCheck.UNAVAILABLE
        if response.status_code == 200:
            return KeyCheck.VALID
        logger.warning("API key validation failed: %s", response.status_code)
        # Only these two are Plane's verdict on the key. A 429, a 5xx or a 404 (a
        # base URL that is not a Plane instance) says nothing about it.
        if response.status_code in (401, 403):
            return KeyCheck.INVALID
        return KeyCheck.UNAVAILABLE

    async def verify_token(self, token: str) -> AccessToken | None:
        if not token:
            return None

        try:
            headers = get_http_headers()
        except RuntimeError:
            # No active HTTP request available (e.g., stdio transport)
            logger.debug("No active HTTP request available for header check")
            return None

        workspace_slug = headers.get(WORKSPACE_HEADER)
        if not workspace_slug:
            logger.warning("API key supplied without the X-Workspace-Slug header")
            return None
        if not is_workspace_slug(workspace_slug):
            logger.warning("X-Workspace-Slug is not a workspace slug")
            return None

        if await self.check_api_key(token) is not KeyCheck.VALID:
            return None

        return AccessToken(
            # As it was checked, so a tool sends Plane the same key.
            token=token.strip(),
            client_id="api_key_header_user",
            scopes=["read", "write"],
            expires_at=int(time.time() + 3600),
            claims={
                "auth_method": API_KEY_AUTH,
                "workspace_slug": workspace_slug,
            },
        )


# No quotation marks: this is also sent inside a quoted header value.
REJECTED_KEY = (
    "Plane rejected this API key. Check that it was copied whole and has not been revoked or expired, "
    "then put a working key in your MCP client's configuration. There is no sign-in flow to retry."
)


class RefuseWhatIsNotACredentialError:
    """Answer the refusals a token verifier has no way to express.

    `verify_token` can only say valid or not, and "not" reaches the client as
    401 invalid_token with advice written for OAuth: clear your tokens and the
    client will register again. Nothing here is OAuth, so that advice is wrong
    every time, and the status is wrong too when Plane merely failed to respond
    or the slug is missing or malformed: a client that drops a good key on every
    upstream blip has to be set up again. This runs in front of the verifier and
    answers each of those cases itself, in words that say what to fix.
    """

    def __init__(self, app: ASGIApp, provider: PlaneHeaderAuthProvider) -> None:
        self.app = app
        self.provider = provider

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] != "OPTIONS":
            headers = Headers(scope=scope)
            scheme, _, token = headers.get("authorization", "").partition(" ")
            slug = headers.get(WORKSPACE_HEADER)
            if scheme.lower() == "bearer" and token.strip():
                if not slug:
                    await _refuse(
                        send,
                        400,
                        "invalid_request",
                        "The X-Workspace-Slug header is missing. Send your workspace slug in it.",
                    )
                    return
                if not is_workspace_slug(slug):
                    await _refuse(send, 400, "invalid_request", "X-Workspace-Slug is not a workspace slug.")
                    return
                # The verifier asks again and finds this answer remembered.
                verdict = await self.provider.check_api_key(token)
                if verdict is KeyCheck.INVALID:
                    await _refuse(send, 401, "invalid_token", REJECTED_KEY, challenge=True)
                    return
                if verdict is KeyCheck.UNAVAILABLE:
                    await _refuse(
                        send,
                        503,
                        "temporarily_unavailable",
                        "Plane could not be reached to check the API key. The key was not rejected: try again shortly.",
                        retry_after=RETRY_AFTER_SECONDS,
                    )
                    return
        await self.app(scope, receive, send)


async def _refuse(
    send: Send,
    status: int,
    error: str,
    description: str,
    retry_after: int | None = None,
    challenge: bool = False,
) -> None:
    body = json.dumps({"error": error, "error_description": description}).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    if challenge:
        headers.append((b"www-authenticate", f'Bearer error="{error}", error_description="{description}"'.encode()))
    if retry_after is not None:
        headers.append((b"retry-after", str(retry_after).encode()))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})
