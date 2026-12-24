# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Where this server finds the Plane instance it talks to.

There is deliberately no default base URL. This server is meant for a
self-hosted Plane, and a fallback to a hosted instance would send a
self-hoster's API key to a server that is not theirs the first time the
variable is misspelt or left out.
"""

from __future__ import annotations

import os
from urllib.parse import urlsplit


class ConfigurationError(RuntimeError):
    """The environment is missing something the server cannot run without."""


def sendable_api_key(value: str | None) -> str | None:
    """`value` without surrounding whitespace, or None when it cannot be sent as a header.

    Checked before the key reaches an HTTP library: the library's own complaint about
    a header it cannot send quotes the header, and that complaint is logged.
    """
    key = (value or "").strip()
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        return None
    return key


def plane_base_url() -> str:
    """The Plane origin to call, without a trailing slash.

    PLANE_INTERNAL_BASE_URL wins when set: inside a compose or cluster network
    the API is usually reachable at a private address (http://api:8000) that is
    faster, and sometimes the only one that resolves, from this container.
    """
    # A blank internal value counts as unset, as a blank public one does.
    name = "PLANE_INTERNAL_BASE_URL" if (os.getenv("PLANE_INTERNAL_BASE_URL") or "").strip() else "PLANE_BASE_URL"
    base_url = (os.getenv(name) or "").strip().rstrip("/")
    if not base_url:
        raise ConfigurationError(
            "PLANE_BASE_URL is not set. Set it to the URL of your Plane instance, for example https://plane.example.com."
        )
    parts = urlsplit(base_url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        # Caught here, or every request fails later looking like a rejected API key.
        raise ConfigurationError(f"{name} must be a full URL such as https://plane.example.com, not {base_url!r}.")
    return base_url
