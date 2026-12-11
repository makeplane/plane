# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Only a session from the god-mode sign-in opens the admin API.

Before the fix, the middleware chose the admin cookie by path but trusted any session in it, so an
instance admin's ordinary app session key, sent as ``admin-session-id``, reached
``/api/instances/admins/me/`` and ``/api/instances/configurations/`` without the admin sign-in.
"""

from uuid import uuid4

import pytest
from django.conf import settings
from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from plane.db.models import User
from plane.license.models import Instance, InstanceAdmin

PASSWORD = "Admin-pass-123!"
ADMIN_PATHS = ["/api/instances/admins/me/", "/api/instances/configurations/"]


def browser():
    return Client(HTTP_USER_AGENT="Mozilla/5.0")


@pytest.fixture(autouse=True)
def _clear_throttle():
    cache.delete_pattern("throttle_authentication_*")
    yield
    cache.delete_pattern("throttle_authentication_*")


@pytest.fixture
def admin(db):
    instance = Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid4()),
        current_version="1.0.0",
        domain="http://localhost:8000",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )
    user = User.objects.create(email="god@plane.so", username="god", is_active=True)
    user.set_password(PASSWORD)
    user.save()
    InstanceAdmin.objects.create(user=user, instance=instance, role=20)
    return user


@pytest.mark.contract
@pytest.mark.django_db
class TestAdminSessionScope:
    @pytest.mark.parametrize("path", ADMIN_PATHS)
    def test_app_session_sent_as_admin_cookie_is_refused(self, admin, path):
        app = browser()
        app.force_login(admin)
        app_session_key = app.cookies[settings.SESSION_COOKIE_NAME].value

        replay = browser()
        replay.cookies[settings.ADMIN_SESSION_COOKIE_NAME] = app_session_key

        assert replay.get(path).status_code in (401, 403)

    @pytest.mark.parametrize("path", ADMIN_PATHS)
    def test_god_mode_sign_in_session_is_accepted(self, admin, path):
        client = browser()
        response = client.post("/api/instances/admins/sign-in/", {"email": admin.email, "password": PASSWORD})
        assert "error_code" not in response.url

        assert client.get(path).status_code == 200
