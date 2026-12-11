# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Anonymous probing must not reveal which accounts exist or are deactivated."""

from uuid import uuid4

import pytest
from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from plane.db.models import User
from plane.license.models import Instance

PASSWORD = "Str0ng-Pass!42"
ADMIN_SIGN_IN = "/api/instances/admins/sign-in/"


@pytest.fixture(autouse=True)
def _clean_state(db):
    cache.delete_pattern("throttle_authentication*")
    yield
    cache.delete_pattern("throttle_authentication*")


@pytest.fixture
def setup_instance(db):
    return Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid4()),
        current_version="1.0.0",
        domain="http://localhost:8000",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )


def _user(email, **kw):
    user = User.objects.create(email=email, username=uuid4().hex, **kw)
    user.set_password(PASSWORD)
    user.save()
    return user


@pytest.mark.contract
@pytest.mark.django_db
class TestAdminSignInUniformErrors:
    def _error(self, email, password):
        response = Client(HTTP_USER_AGENT="Mozilla/5.0").post(ADMIN_SIGN_IN, {"email": email, "password": password})
        assert response.status_code == 302
        return response.url

    def test_missing_deactivated_and_wrong_password_look_alike(self, setup_instance):
        _user("gone@plane.so", is_active=False)
        _user("active@plane.so", is_active=True)
        for email in ["nobody@plane.so", "gone@plane.so", "active@plane.so"]:
            url = self._error(email, "wrong")
            assert "ADMIN_AUTHENTICATION_FAILED" in url, url
            assert "DOES_NOT_EXIST" not in url and "DEACTIVATED" not in url


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/auth/email-check/", "/auth/spaces/email-check/"])
def test_email_check_is_throttled_per_email_across_ips(setup_instance, path):
    statuses = [
        Client(REMOTE_ADDR=f"10.0.0.{i}")
        .post(path, {"email": "victim@plane.so"}, content_type="application/json")
        .status_code
        for i in range(8)
    ]
    assert statuses[:5] == [200] * 5
    assert 429 in statuses[5:]


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/auth/email-check/", "/auth/spaces/email-check/"])
def test_email_check_unencodable_email_is_a_validation_error(setup_instance, path):
    response = Client().post(path, '{"email": "\\ud800@plane.so"}', content_type="application/json")
    assert response.status_code == 400
