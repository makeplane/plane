# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Past a daily number of wrong passwords, only browsers that signed in to the account before may use its password.

Other browsers sign in with an email code or a password reset. The count alone never refuses a known
browser, so it cannot keep the account owner out.
"""

# Python imports
import os

# Django imports
from django.conf import settings
from django.core.cache import cache
from django.utils.crypto import constant_time_compare, salted_hmac

# Module imports
from plane.authentication.utils.password import count_in_window
from plane.license.utils.instance_value import get_configuration_value

# Wrong passwords per account and day, across all clients and sign-in pages
WRONG_PASSWORDS_PER_DAY = 50
WRONG_PASSWORDS_WINDOW = 86400

KNOWN_BROWSER_COOKIE = "known-browser"
KNOWN_BROWSER_COOKIE_AGE = 365 * 86400
# Accounts remembered per browser; the one signed in to longest ago is dropped first
KNOWN_BROWSER_ACCOUNTS = 10


def _digest(purpose, value):
    return salted_hmac(f"plane.{purpose}", value, algorithm="sha256").hexdigest()


def _account(user):
    # Includes the password hash, so a new password starts a new count and ends every known browser
    return f"{user.pk}:{user.password}"


def _wrong_passwords_key(user, email):
    return f"wrong_passwords:{_digest('wrong_passwords', _account(user) if user else email)}"


def _known_browser_token(user):
    return _digest("known_browser", _account(user))[:32]


def _known_browser_tokens(request):
    return request.COOKIES.get(KNOWN_BROWSER_COOKIE, "").split(".")


def password_attempt_allowed(request, user, email):
    """Count a password attempt, before the password is checked. False when it must not be checked.

    ``user`` is None when the email has no account; those attempts are counted by email.
    """
    if count_in_window(_wrong_passwords_key(user, email), WRONG_PASSWORDS_WINDOW) <= WRONG_PASSWORDS_PER_DAY:
        return True
    if user:
        token = _known_browser_token(user)
        if any(constant_time_compare(token, known) for known in _known_browser_tokens(request)):
            return True
    # Without email there is no code and no reset, so the password stays the only way in
    (EMAIL_HOST,) = get_configuration_value([{"key": "EMAIL_HOST", "default": os.environ.get("EMAIL_HOST")}])
    return not EMAIL_HOST


def forget_password_attempt(user, email):
    """Take back a counted attempt whose password was right."""
    try:
        cache.decr(_wrong_passwords_key(user, email))
    except ValueError:
        pass  # the window ended in between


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
