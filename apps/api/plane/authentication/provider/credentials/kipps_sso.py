# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import base64
import hashlib
import hmac
import json
import os
import time

from plane.authentication.adapter.credential import CredentialAdapter
from plane.authentication.adapter.error import (
    AUTHENTICATION_ERROR_CODES,
    AuthenticationException,
)
from plane.settings.redis import redis_instance


class KippsSSOProvider(CredentialAdapter):
    """
    Verifies a one-time, HMAC-signed handoff code issued by the Kipps (aibot)
    backend, proving the user already authenticated there. On success, logs
    the user into Plane without a separate password/magic-code step.
    """

    provider = "kipps-sso"

    def __init__(self, request, code, callback=None):
        super().__init__(request=request, provider=self.provider, callback=callback)
        self.code = code

    def _verify_and_decode(self):
        secret = os.environ.get("PLANE_SSO_SECRET", "")
        if not secret:
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["KIPPS_SSO_NOT_CONFIGURED"],
                error_message="KIPPS_SSO_NOT_CONFIGURED",
                payload={},
            )

        try:
            payload_b64, signature = self.code.split(".", 1)
            payload_bytes = base64.urlsafe_b64decode(payload_b64.encode())
        except ValueError:
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["INVALID_KIPPS_SSO_CODE"],
                error_message="INVALID_KIPPS_SSO_CODE",
                payload={},
            )

        expected_signature = hmac.new(
            secret.encode(), payload_bytes, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected_signature, signature):
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["INVALID_KIPPS_SSO_CODE"],
                error_message="INVALID_KIPPS_SSO_CODE",
                payload={},
            )

        payload = json.loads(payload_bytes)
        if int(payload.get("expires_at", 0)) < int(time.time()):
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["EXPIRED_KIPPS_SSO_CODE"],
                error_message="EXPIRED_KIPPS_SSO_CODE",
                payload={},
            )

        # Each code works once
        if not redis_instance().set(f"kipps_sso:{signature}", 1, nx=True, ex=120):
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["INVALID_KIPPS_SSO_CODE"],
                error_message="INVALID_KIPPS_SSO_CODE",
                payload={},
            )

        return payload

    def set_user_data(self):
        payload = self._verify_and_decode()
        email = payload["email"]
        self.workspace_slug = payload.get("workspace_slug")
        self.workspace_name = payload.get("workspace_name") or self.workspace_slug
        self.next_path = payload.get("next_path")
        super().set_user_data(
            {
                "email": email,
                "user": {
                    "avatar": "",
                    "first_name": "",
                    "last_name": "",
                    "provider_id": "",
                    "is_password_autoset": True,
                },
            }
        )
