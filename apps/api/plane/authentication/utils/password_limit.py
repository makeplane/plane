# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Past a daily number of wrong passwords, only browsers that signed in to the account before may use its password.

Other browsers sign in with an email code or a password reset. The count alone never refuses a known
browser, so it cannot keep the account owner out.
"""

# Python imports
import os
import time
from uuid import uuid4

# Django imports
from django.conf import settings
from django.utils.crypto import constant_time_compare, salted_hmac

# Module imports
from plane.license.utils.instance_value import get_configuration_value
from plane.settings.redis import redis_instance

# Wrong passwords per account and day, across all clients and sign-in pages
WRONG_PASSWORDS_PER_DAY = 50
WRONG_PASSWORDS_WINDOW = 86400
# A check that has not finished by then, e.g. because the server stopped, no longer holds a place
PASSWORD_CHECK_SECONDS = 60

KNOWN_BROWSER_COOKIE = "known-browser"
KNOWN_BROWSER_COOKIE_AGE = 365 * 86400
# Accounts remembered per browser; the one signed in to longest ago is dropped first
KNOWN_BROWSER_ACCOUNTS = 10

# KEYS: the count of wrong passwords, the checks still running. ARGV starts with this check.
# Running checks hold a place, so checks that overlap cannot pass the limit together, but only a
# finished wrong password is ever counted.
_START_CHECK = """
redis.call("ZREMRANGEBYSCORE", KEYS[2], "-inf", ARGV[2])
if tonumber(redis.call("GET", KEYS[1]) or "0") + redis.call("ZCARD", KEYS[2]) >= tonumber(ARGV[3]) then
    return 0
end
redis.call("ZADD", KEYS[2], ARGV[2] + ARGV[4], ARGV[1])
redis.call("EXPIRE", KEYS[2], ARGV[4])
return 1
"""
_FINISH_CHECK = """
redis.call("ZREM", KEYS[2], ARGV[1])
if ARGV[2] == "1" and redis.call("INCR", KEYS[1]) == 1 then
    redis.call("EXPIRE", KEYS[1], ARGV[3])
end
"""


def _digest(purpose, value):
    return salted_hmac(f"plane.{purpose}", value, algorithm="sha256").hexdigest()


def _account(user):
    # Includes the password hash, so a new password starts a new count and ends every known browser
    return f"{user.pk}:{user.password}"


def _known_browser_token(user):
    return _digest("known_browser", _account(user))[:32]


def _known_browser_tokens(request):
    return request.COOKIES.get(KNOWN_BROWSER_COOKIE, "").split(".")


def start_password_check(request, user, email):
    """Ask to check a password. None when the limit is reached and the password must not be checked.

    Give the result to ``finish_password_check``. ``user`` is None when the email has no account;
    those checks are counted by email.
    """
    account = _digest("wrong_passwords", _account(user) if user else email)
    check = (f"wrong_passwords:{account}", f"password_checks:{account}", uuid4().hex)
    if redis_instance().eval(_START_CHECK, 2, *check, time.time(), WRONG_PASSWORDS_PER_DAY, PASSWORD_CHECK_SECONDS):
        return check
    if user:
        token = _known_browser_token(user)
        if any(constant_time_compare(token, known) for known in _known_browser_tokens(request)):
            return check
    # Without email there is no code and no reset, so the password stays the only way in
    (EMAIL_HOST,) = get_configuration_value([{"key": "EMAIL_HOST", "default": os.environ.get("EMAIL_HOST")}])
    return None if EMAIL_HOST else check


def finish_password_check(check, wrong):
    """End a check from ``start_password_check``. Only a wrong password is added to the count."""
    redis_instance().eval(_FINISH_CHECK, 2, *check, int(wrong), WRONG_PASSWORDS_WINDOW)


def remember_browser(request, user):
    """Let this browser keep using the account's password. The session middleware sends the cookie."""
    # A DRF request wraps the Django request that the middleware sees
    getattr(request, "_request", request).known_browser_user = user


def set_known_browser_cookie(request, response):
    user = getattr(request, "known_browser_user", None)
    if user is None:
        return
    token = _known_browser_token(user)
    tokens = [token, *(known for known in _known_browser_tokens(request) if known and known != token)]
    response.set_cookie(
        KNOWN_BROWSER_COOKIE,
        ".".join(tokens[:KNOWN_BROWSER_ACCOUNTS]),
        max_age=KNOWN_BROWSER_COOKIE_AGE,
        domain=settings.SESSION_COOKIE_DOMAIN,
        path=settings.SESSION_COOKIE_PATH,
        secure=settings.SESSION_COOKIE_SECURE or None,
        httponly=True,
        samesite=settings.SESSION_COOKIE_SAMESITE,
    )
