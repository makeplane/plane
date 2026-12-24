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

from plane.authentication.utils.password import FORGOT_PASSWORD_EMAILS_PER_RECIPIENT
from plane.db.models import User
from plane.license.models import Instance

EMAIL = "victim@plane.so"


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
class TestForgotPasswordRecipientLimit:
    """Reset emails per recipient are capped across all clients."""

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
    def test_reset_emails_capped_per_recipient(self, setup, url, task):
        with patch(task) as send:
            for index in range(FORGOT_PASSWORD_EMAILS_PER_RECIPIENT):
                cache.delete_pattern("throttle_authentication_*")
                response = APIClient().post(url, {"email": EMAIL}, format="json", REMOTE_ADDR=f"10.0.0.{index}")
                assert response.status_code == status.HTTP_200_OK

            cache.delete_pattern("throttle_authentication_*")
            response = APIClient().post(url, {"email": EMAIL}, format="json", REMOTE_ADDR="10.0.1.1")
            assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
            assert send.call_count == FORGOT_PASSWORD_EMAILS_PER_RECIPIENT


@pytest.mark.contract
@pytest.mark.parametrize(
    "url, task",
    [
        ("/auth/forgot-password/", "plane.authentication.views.app.password_management.forgot_password.delay"),
        ("/auth/spaces/forgot-password/", "plane.authentication.views.space.password_management.forgot_password.delay"),
    ],
)
def test_reset_email_matches_regardless_of_case(setup, url, task):
    with patch(task) as send:
        response = APIClient().post(url, {"email": "  Victim@Plane.SO "}, format="json")

    assert response.status_code == status.HTTP_200_OK, response.content
    assert send.call_args.args[1] == EMAIL
