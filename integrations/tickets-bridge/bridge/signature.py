# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Verify the ``X-Plane-Signature`` header Plane adds to every webhook."""

from __future__ import annotations

import hashlib
import hmac
import json


def sign(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def verify_signature(secret: str, raw_body: bytes, signature: str | None) -> bool:
    if not secret or not signature:
        return False
    if hmac.compare_digest(sign(secret, raw_body), signature):
        return True
    # Plane signs json.dumps(payload) with default separators; re-serialize in
    # case a proxy re-encoded the body on the way.
    try:
        canonical = json.dumps(json.loads(raw_body)).encode("utf-8")
    except ValueError:
        return False
    return hmac.compare_digest(sign(secret, canonical), signature)
