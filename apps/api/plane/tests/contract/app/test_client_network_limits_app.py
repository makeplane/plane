# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Limits per client count an IPv6 /64 network as one client; stored addresses stay complete."""

from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.core.cache.backends.locmem import LocMemCache
from django.test import Client
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from plane.authentication.provider.credentials.magic_code import MagicCodeProvider
from plane.authentication.rate_limit import AuthenticationThrottle
from plane.db.models import User
from plane.license.models import Instance
from plane.settings.redis import redis_instance

EMAIL = "client-network@plane.so"
PASSWORD = "Client-network-7731!"

# First address, second address, whether both spend the same limit
PAIRS = [
    pytest.param("2001:db8:0:1::1", "2001:db8:0:1:ffff::9", True, id="same-ipv6-network"),
    pytest.param("2001:db8:0:1::1", "2001:db8:0:2::1", False, id="other-ipv6-network"),
    pytest.param("203.0.113.9", "203.0.113.10", False, id="neighbouring-ipv4"),
    pytest.param("203.0.113.9", "::ffff:203.0.113.9", True, id="ipv4-mapped"),
    pytest.param("::ffff:203.0.113.9", "::ffff:203.0.113.10", False, id="neighbouring-ipv4-mapped"),
    pytest.param("unknown", "unknown", True, id="not-an-address"),
]


@pytest.fixture(autouse=True)
def clean_limits(monkeypatch, settings):
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
    monkeypatch.setattr(SimpleRateThrottle, "cache", LocMemCache(f"throttle-{uuid4().hex}", {}))
    ri = redis_instance()
    yield
    cache.delete_pattern("throttle_authentication_*")
    for key in ri.scan_iter(f"*{EMAIL}*"):
        ri.delete(key)


@pytest.fixture
def user(db):
    Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid4()),
        current_version="1.0.0",
        domain="http://localhost:8000",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )
    user = User.objects.create(email=EMAIL, username=EMAIL, is_email_verified=True)
    user.set_password(PASSWORD)
    user.save()
    return user


def _sign_in(ip, path="/auth/sign-in/", client=None, **data):
    data = {"email": EMAIL, **data}
    return (client or Client()).post(path, data, HTTP_X_FORWARDED_FOR=ip, HTTP_USER_AGENT="pytest").url


@pytest.mark.contract
@pytest.mark.django_db
class TestClientNetworkLimits:
    @pytest.mark.parametrize("first, second, shared", PAIRS)
    def test_sign_in_limit(self, user, monkeypatch, first, second, shared):
        monkeypatch.setattr(AuthenticationThrottle, "rate", "1/minute")
        assert "RATE_LIMIT_EXCEEDED" not in _sign_in(first, password="wrong")
        assert ("RATE_LIMIT_EXCEEDED" in _sign_in(second, password="wrong")) is shared

    @pytest.mark.parametrize("first, second, shared", PAIRS)
    def test_default_limit_for_signed_out_requests(self, user, monkeypatch, first, second, shared):
        monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "anon", "1/minute")
        client = APIClient()
        assert client.get("/api/instances/", HTTP_X_FORWARDED_FOR=first).status_code == 200
        response = client.get("/api/instances/", HTTP_X_FORWARDED_FOR=second)
        assert response.status_code == (429 if shared else 200)

    @patch("plane.authentication.views.app.magic.magic_link.delay")
    def test_code_requests(self, magic_link, user, monkeypatch):
        monkeypatch.setenv("EMAIL_HOST", "smtp.example.com")
        monkeypatch.setattr(AuthenticationThrottle, "rate", "1000/minute")

        def request_code(ip):
            data = {"email": EMAIL}
            return APIClient().post("/auth/magic-generate/", data, format="json", HTTP_X_FORWARDED_FOR=ip).status_code

        for i in range(MagicCodeProvider.MAX_CODES_PER_WINDOW):
            assert request_code(f"2001:db8:0:1::{i + 1}") == 200

        assert request_code("2001:db8:0:1::99") == 400
        assert request_code("2001:db8:0:2::1") == 200

    @patch("plane.authentication.views.app.magic.magic_link.delay")
    def test_wrong_codes(self, magic_link, user, monkeypatch):
        monkeypatch.setenv("EMAIL_HOST", "smtp.example.com")
        monkeypatch.setattr(AuthenticationThrottle, "rate", "1000/minute")
        response = APIClient().post("/auth/magic-generate/", {"email": EMAIL}, format="json")
        assert response.status_code == 200
        token = magic_link.call_args.args[2]

        for i in range(MagicCodeProvider.MAX_VERIFY_ATTEMPTS):
            _sign_in(f"2001:db8:0:1::{i + 1}", "/auth/magic-sign-in/", code="000000")

        assert "EMAIL_CODE_ATTEMPT_EXHAUSTED" in _sign_in("2001:db8:0:1::99", "/auth/magic-sign-in/", code="000000")
        assert "error_code" not in _sign_in("2001:db8:0:2::1", "/auth/magic-sign-in/", code=token)

    def test_stored_addresses_stay_complete(self, user):
        client = Client()
        assert "error_code" not in _sign_in("2001:db8:0:1::1", client=client, password=PASSWORD)
        user.refresh_from_db()
        assert user.last_login_ip == "2001:db8:0:1::1"
        assert client.session["device_info"]["ip_address"] == "2001:db8:0:1::1"
