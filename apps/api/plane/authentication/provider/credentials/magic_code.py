# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import json
import os
import secrets

# Django imports
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

# Module imports
from plane.authentication.adapter.credential import CredentialAdapter
from plane.license.utils.instance_value import get_configuration_value
from plane.settings.redis import redis_instance
from plane.authentication.adapter.error import (
    AUTHENTICATION_ERROR_CODES,
    AuthenticationException,
)
from plane.db.models import User, WorkspaceMemberInvite
from plane.authentication.rate_limit import AuthenticationThrottle


class MagicCodeProvider(CredentialAdapter):
    provider = "magic-code"

    # Max wrong-code verification attempts per issued token and client IP.
    # One client cannot spend more than this, and cannot invalidate the code.
    MAX_VERIFY_ATTEMPTS = 5

    # Max wrong-code attempts per issued token across all clients, after which
    # the token is invalidated. Prevents brute-forcing the 8-digit code space
    # within the token TTL window. A LONG_CODE_DIGITS code is not invalidated:
    # its length and the per-client limit are enough.
    MAX_VERIFY_ATTEMPTS_TOTAL = 25

    # Codes issued per email and client IP are capped per window, independent
    # of token lifetime: the first code plus three regenerations. The email as
    # a whole has a higher cap, so one client cannot lock the address out for
    # everyone else. The window starts at the first code and is not extended by
    # later requests.
    MAX_CODES_PER_WINDOW = 4
    MAX_CODES_PER_WINDOW_TOTAL = 12
    ISSUE_WINDOW_SECONDS = 600

    # Wrong codes entered for an email are counted for a day, across every code
    # issued to it. Past this many, new codes are longer. The count never
    # refuses anyone, so it cannot block the address owner.
    WRONG_CODES_BEFORE_LONG_CODE = 20
    WRONG_CODES_WINDOW_SECONDS = 86400
    CODE_DIGITS = 8
    LONG_CODE_DIGITS = 12

    # Atomic INCR + first-time EXPIRE for the verify-attempt and issued-code
    # counters. Using dedicated counter keys with this script makes the
    # increment safe under concurrent requests; a plain JSON read/modify/write
    # would race and let parallel requests exceed the cap.
    _INCREMENT_COUNTER_SCRIPT = (
        'local count = redis.call("INCR", KEYS[1]) '
        'if count == 1 then '
        '    redis.call("EXPIRE", KEYS[1], tonumber(ARGV[1])) '
        'end '
        'return count'
    )

    # Deletes a code and its counters if the code is still the one read as ARGV[1]. Returns 0
    # when it is not: another request used it, or a new code replaced it.
    _REMOVE_CODE_SCRIPT = (
        'if redis.call("GET", KEYS[1]) == ARGV[1] then return redis.call("DEL", unpack(KEYS)) end return 0'
    )

    # Codes are stored under "magic_<email>". Counter keys start differently, so
    # a counter and a code can never share a key.
    @staticmethod
    def _verify_attempts_key(token_key):
        return f"magic-code:verify_attempts:{token_key}"

    @staticmethod
    def _verify_ips_key(token_key):
        return f"magic-code:verify_ips:{token_key}"

    @staticmethod
    def _issued_key(token_key):
        return f"magic-code:issued:{token_key}"

    @staticmethod
    def _wrong_codes_key(token_key):
        return f"magic-code:wrong_codes:{token_key}"

    def _client_ip(self):
        return AuthenticationThrottle().get_ident(self.request)

    def _issued_ip_key(self, token_key):
        return f"magic-code:issued_ip:{self._client_ip()}:{token_key}"

    def __init__(self, request, key, code=None, callback=None):
        (EMAIL_HOST, ENABLE_MAGIC_LINK_LOGIN) = get_configuration_value(
            [
                {"key": "EMAIL_HOST", "default": os.environ.get("EMAIL_HOST")},
                {
                    "key": "ENABLE_MAGIC_LINK_LOGIN",
                    "default": os.environ.get("ENABLE_MAGIC_LINK_LOGIN", "1"),
                },
            ]
        )

        if not (EMAIL_HOST):
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["SMTP_NOT_CONFIGURED"],
                error_message="SMTP_NOT_CONFIGURED",
                payload={"email": str(key)},
            )

        if ENABLE_MAGIC_LINK_LOGIN == "0":
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["MAGIC_LINK_LOGIN_DISABLED"],
                error_message="MAGIC_LINK_LOGIN_DISABLED",
                payload={"email": str(key)},
            )

        super().__init__(request=request, provider=self.provider, callback=callback)
        self.key = key
        self.code = code

    def initiate(self):
        ri = redis_instance()

        key = "magic_" + str(self.key)

        # Admit against the per-client budget first, so a refused client never uses up the
        # email-wide budget that the address owner depends on.
        issued_by_ip = int(
            ri.eval(
                self._INCREMENT_COUNTER_SCRIPT,
                1,
                self._issued_ip_key(key),
                self.ISSUE_WINDOW_SECONDS,
            )
        )
        issued = 0
        if issued_by_ip <= self.MAX_CODES_PER_WINDOW:
            issued = int(
                ri.eval(
                    self._INCREMENT_COUNTER_SCRIPT,
                    1,
                    self._issued_key(key),
                    self.ISSUE_WINDOW_SECONDS,
                )
            )
        if issued > self.MAX_CODES_PER_WINDOW_TOTAL or issued_by_ip > self.MAX_CODES_PER_WINDOW:
            email = str(self.key)
            # With sign up disabled the SIGN_UP variant would tell an outsider there is no account
            if self.is_signup_disabled() or User.objects.filter(email=email).exists():
                raise AuthenticationException(
                    error_code=AUTHENTICATION_ERROR_CODES["EMAIL_CODE_ATTEMPT_EXHAUSTED_SIGN_IN"],
                    error_message="EMAIL_CODE_ATTEMPT_EXHAUSTED_SIGN_IN",
                    payload={"email": email},
                )
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["EMAIL_CODE_ATTEMPT_EXHAUSTED_SIGN_UP"],
                error_message="EMAIL_CODE_ATTEMPT_EXHAUSTED_SIGN_UP",
                payload={"email": email},
            )

        ## Generate a random token
        wrong_codes = int(ri.get(self._wrong_codes_key(key)) or 0)
        digits = self.LONG_CODE_DIGITS if wrong_codes >= self.WRONG_CODES_BEFORE_LONG_CODE else self.CODE_DIGITS
        smallest = 10 ** (digits - 1)
        token = str(secrets.randbelow(9 * smallest) + smallest)

        # current_attempt is kept only so pre-upgrade pods can read the record
        # during a rolling deploy; drop it next release.
        ri.set(key, json.dumps({"current_attempt": 0, "email": str(self.key), "token": token}), ex=600)
        # Reset the verify-attempt counter so each newly issued token starts
        # with a fresh budget of MAX_VERIFY_ATTEMPTS.
        ri.delete(self._verify_attempts_key(key), self._verify_ips_key(key))
        return key, token

    def may_send_code(self):
        """With sign up disabled only an account or an invitee is emailed a code."""
        email = str(self.key)
        return (
            not self.is_signup_disabled()
            or User.objects.filter(email=email).exists()
            or WorkspaceMemberInvite.objects.filter(email__iexact=email).exists()
        )

    @staticmethod
    def _raise_for_email(error, email):
        """Raise ``error`` as its SIGN_IN or SIGN_UP variant, depending on whether the user exists."""
        variant = "SIGN_IN" if User.objects.filter(email=email).exists() else "SIGN_UP"
        error_message = f"{error}_{variant}"
        raise AuthenticationException(
            error_code=AUTHENTICATION_ERROR_CODES[error_message],
            error_message=error_message,
            payload={"email": email},
        )

    @staticmethod
    def _read_record(raw):
        """The stored code and email, or None when the record is missing or unreadable."""
        try:
            data = json.loads(raw or "null")
        except ValueError:
            return None
        return data if isinstance(data, dict) and "token" in data and "email" in data else None

    def set_user_data(self):
        email = str(self.key).replace("magic_", "", 1)
        try:
            validate_email(email)
        except ValidationError:
            self._raise_for_email("INVALID_EMAIL_MAGIC", email)

        ri = redis_instance()
        attempts_key = self._verify_attempts_key(self.key)
        ips_key = self._verify_ips_key(self.key)
        if ri.exists(self.key):
            # Count the attempt before comparing, so at most MAX_VERIFY_ATTEMPTS
            # codes are compared against a token, including concurrent ones.
            # The Lua script sets the TTL only on the first increment, so the
            # counter expires with the token. ri.ttl() returns -2 (missing),
            # -1 (no expiry), 0 (under one second left) or a positive int.
            # Clamp to >=1 because EXPIRE key 0 deletes the key immediately,
            # which would reset the count.
            remaining_ttl = ri.ttl(self.key)
            if remaining_ttl is None or remaining_ttl <= 0:
                remaining_ttl = 1
            # Per-client count first: a client that spends its own budget is refused without
            # touching the token-wide count, so it cannot invalidate the code for everyone else.
            ip_attempts = ri.hincrby(ips_key, self._client_ip(), 1)
            ri.expire(ips_key, remaining_ttl)
            if ip_attempts > self.MAX_VERIFY_ATTEMPTS:
                self._raise_for_email("EMAIL_CODE_ATTEMPT_EXHAUSTED", email)
            verify_attempts = int(ri.eval(self._INCREMENT_COUNTER_SCRIPT, 1, attempts_key, remaining_ttl))

            # Read the token after counting the attempt: a token removed in the
            # meantime is reported as expired rather than compared.
            raw = ri.get(self.key)
            data = self._read_record(raw)
            has_total_limit = data is not None and len(str(data["token"])) < self.LONG_CODE_DIGITS
            exhausted = has_total_limit and verify_attempts > self.MAX_VERIFY_ATTEMPTS_TOTAL
            if data is not None and not exhausted:
                if str(data["token"]) == str(self.code):
                    # Only the request that removes the code may use it. The day-long
                    # wrong-code count stays until its window ends.
                    issued_key = self._issued_key(self.key)
                    if not ri.eval(self._REMOVE_CODE_SCRIPT, 4, self.key, attempts_key, ips_key, issued_key, raw):
                        self._raise_for_email("EXPIRED_MAGIC_CODE", email)
                    super().set_user_data(
                        {
                            "email": data["email"],
                            "user": {
                                "avatar": "",
                                "first_name": "",
                                "last_name": "",
                                "provider_id": "",
                                "is_password_autoset": True,
                            },
                        }
                    )
                    return
                ri.eval(
                    self._INCREMENT_COUNTER_SCRIPT,
                    1,
                    self._wrong_codes_key(self.key),
                    self.WRONG_CODES_WINDOW_SECONDS,
                )
                if ip_attempts == self.MAX_VERIFY_ATTEMPTS:
                    self._raise_for_email("EMAIL_CODE_ATTEMPT_EXHAUSTED", email)
                exhausted = has_total_limit and verify_attempts == self.MAX_VERIFY_ATTEMPTS_TOTAL

            if exhausted:
                # Invalidate the token and its verify counters in one step so
                # further attempts must regenerate; regeneration is capped by
                # the separate issued-code counter, which is left in place.
                ri.eval(self._REMOVE_CODE_SCRIPT, 3, self.key, attempts_key, ips_key, raw)
                self._raise_for_email("EMAIL_CODE_ATTEMPT_EXHAUSTED", email)
            if data is not None:
                self._raise_for_email("INVALID_MAGIC_CODE", email)

        self._raise_for_email("EXPIRED_MAGIC_CODE", email)
