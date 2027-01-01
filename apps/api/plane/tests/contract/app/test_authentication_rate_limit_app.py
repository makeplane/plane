# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The sign-in limit per client also holds for requests that arrive at the same time."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.db import connections
from redis.exceptions import ConnectionError as RedisConnectionError
from rest_framework.test import APIClient

from plane.authentication.rate_limit import AuthenticationThrottle

LIMIT = 5
REFUSED = "RATE_LIMIT_EXCEEDED"

SIGN_IN = "/auth/sign-in/"
EMAIL_CHECK = "/auth/email-check/"

# Every route behind the limit, except the email change code request, which has a second limit in front
ROUTES = [
    SIGN_IN,
    "/auth/sign-up/",
    "/auth/magic-generate/",
    "/auth/magic-sign-in/",
    "/auth/magic-sign-up/",
    EMAIL_CHECK,
    "/auth/forgot-password/",
    "/auth/reset-password/MQ/token/",
    "/auth/change-password/",
    "/auth/spaces/sign-in/",
    "/auth/spaces/sign-up/",
    "/auth/spaces/magic-generate/",
    "/auth/spaces/magic-sign-in/",
    "/auth/spaces/magic-sign-up/",
    "/auth/spaces/email-check/",
    "/auth/spaces/forgot-password/",
    "/auth/spaces/reset-password/MQ/token/",
    "/api/instances/admins/sign-in/",
    "/api/instances/admins/sign-up/",
    "/api/users/me/email/",
]


@pytest.fixture(autouse=True)
def _limit(monkeypatch):
    monkeypatch.setattr(AuthenticationThrottle, "rate", f"{LIMIT}/minute")


def _new_address():
    """A client address no other test has used, so its count starts at zero."""
    return ".".join(str(byte) for byte in uuid4().bytes[:4])


@pytest.fixture
def address():
    return _new_address()


def _is_refused(response):
    return response.status_code == 429 or REFUSED in getattr(response, "url", "")


def _send(path, address, user=None):
    client = APIClient()
    client.force_authenticate(user=user)
    method = client.patch if path == "/api/users/me/email/" else client.post
    return method(path, {"email": "nobody@plane.so", "password": "wrong"}, REMOTE_ADDR=address)


def _passed_at_once(path, address, times, user=None):
    """Send ``times`` requests at the same instant and return how many passed the limit."""
    start = threading.Barrier(times)

    def request(_):
        try:
            start.wait(timeout=10)
            return not _is_refused(_send(path, address, user))
        finally:
            connections.close_all()

    with ThreadPoolExecutor(times) as pool:
        return sum(pool.map(request, range(times)))


def _passed_in_turn(path, address, times):
    return sum(not _is_refused(_send(path, address)) for _ in range(times))


@pytest.mark.contract
@pytest.mark.django_db
class TestAuthenticationRateLimit:
    @pytest.mark.parametrize("path", ROUTES)
    def test_requests_at_the_same_time_share_the_limit(self, path, address, create_user):
        assert _passed_at_once(path, address, 3 * LIMIT, user=create_user) == LIMIT

    def test_bursts_in_a_row_share_the_limit(self, address):
        assert sum(_passed_at_once(SIGN_IN, address, 2 * LIMIT) for _ in range(3)) == LIMIT

    def test_a_partly_used_limit_leaves_only_the_rest(self, address):
        assert _passed_in_turn(SIGN_IN, address, LIMIT - 2) == LIMIT - 2
        assert _passed_at_once(SIGN_IN, address, 2 * LIMIT) == 2

    def test_requests_in_turn_are_refused_after_the_limit(self, address):
        assert [_is_refused(_send(SIGN_IN, address)) for _ in range(LIMIT + 2)] == [False] * LIMIT + [True] * 2

    def test_another_client_is_not_refused(self, address):
        assert _passed_at_once(SIGN_IN, address, 2 * LIMIT) == LIMIT
        assert not _is_refused(_send(SIGN_IN, _new_address()))

    def test_refused_requests_do_not_delay_the_next_window(self, address, monkeypatch):
        monkeypatch.setattr(AuthenticationThrottle, "rate", "2/second")
        assert not _is_refused(_send(SIGN_IN, address))
        window_end = time.monotonic() + 1.05
        assert [_is_refused(_send(SIGN_IN, address)) for _ in range(4)] == [False, True, True, True]
        time.sleep(max(0, window_end - time.monotonic()))
        assert not _is_refused(_send(SIGN_IN, address))

    def test_refused_response(self, address):
        _passed_in_turn(EMAIL_CHECK, address, LIMIT)
        response = _send(EMAIL_CHECK, address)
        assert response.status_code == 429
        assert response.json() == {"error_code": 5900, "error_message": REFUSED}
        assert 1 <= int(response.headers["Retry-After"]) <= 60

        url = _send(SIGN_IN, address).url
        assert "error_code=5900" in url and f"error_message={REFUSED}" in url

    def test_request_list_kept_by_an_older_version_is_left_alone(self, address):
        key, requests = f"throttle_authentication_{address}", [time.time()]
        cache.set(key, requests, 60)
        assert not _is_refused(_send(SIGN_IN, address))
        assert cache.get(key) == requests

    def test_request_fails_when_the_count_cannot_be_kept(self, address):
        with patch("plane.authentication.rate_limit.get_redis_connection", side_effect=RedisConnectionError):
            with pytest.raises(RedisConnectionError):
                _send(SIGN_IN, address)
