# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import uuid
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import User
from plane.license.models import Instance

EMAIL = "user@example.com"


@pytest.fixture(autouse=True)
def _clear_state():
    cache.delete_pattern("throttle_authentication_*")
    cache.delete_pattern("forgot_password_issued:*")
    yield
    cache.delete_pattern("throttle_authentication_*")
    cache.delete_pattern("forgot_password_issued:*")


@pytest.fixture
def setup(db, monkeypatch):
    monkeypatch.setenv("EMAIL_HOST", "smtp.example.com")
    Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid.uuid4()),
        current_version="1.0.0",
        domain="http://localhost:8000",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )
    return User.objects.create(email=EMAIL)


@pytest.mark.contract
class TestForgotPasswordEmailCase:
    """Emails are stored lowercased, so reset lookup must normalize like sign-in."""

    @pytest.mark.parametrize(
        "url, task",
        [
            ("/auth/forgot-password/", "plane.authentication.views.app.password_management.forgot_password.delay"),
            (
                "/auth/spaces/forgot-password/",
                "plane.authentication.views.space.password_management.forgot_password.delay",
            ),
        ],
    )
    @pytest.mark.parametrize("typed_email", ["User@Example.com", "USER@EXAMPLE.COM", "  user@example.com  "])
    def test_mixed_case_email_sends_reset(self, setup, url, task, typed_email):
        with patch(task) as send:
            response = APIClient().post(url, {"email": typed_email}, format="json")
            assert response.status_code == status.HTTP_200_OK
            assert send.call_count == 1
            # Reset mail goes to the stored (lowercased) address.
            assert send.call_args[0][1] == EMAIL
