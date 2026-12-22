# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from zxcvbn import zxcvbn

# Django imports
from django.core.cache import cache

# Score at most this many characters from each end of the password, so the cost of
# scoring stays bounded. The password is strong if either window is strong.
ZXCVBN_MAX_LENGTH = 128


# Reset emails sent per recipient address per window, across all clients.
FORGOT_PASSWORD_EMAILS_PER_RECIPIENT = 5
FORGOT_PASSWORD_WINDOW = 3600


def count_in_window(key, window):
    """Add one to a counter that ends ``window`` seconds after its first use, and return it."""
    if cache.add(key, 1, timeout=window):
        return 1
    try:
        return cache.incr(key)
    except ValueError:
        # The window ended between add and incr: start a new one
        cache.set(key, 1, timeout=window)
        return 1


def forgot_password_email_allowed(email):
    """Count a reset email for this recipient; False once the hourly cap is spent."""
    key = f"forgot_password_issued:{str(email).strip().lower()}"
    return count_in_window(key, FORGOT_PASSWORD_WINDOW) <= FORGOT_PASSWORD_EMAILS_PER_RECIPIENT


def is_password_strong(password):
    windows = {password[:ZXCVBN_MAX_LENGTH], password[-ZXCVBN_MAX_LENGTH:]}
    return any(zxcvbn(window)["score"] >= 3 for window in windows)
