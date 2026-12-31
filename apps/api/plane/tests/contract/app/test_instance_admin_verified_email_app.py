# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Only an account with a verified email can be made an instance admin through the API."""

from uuid import uuid4

import pytest
from django.utils import timezone

from plane.db.models import User
from plane.license.models import Instance, InstanceAdmin

ADMINS_URL = "/api/instances/admins/"
EMAIL = "new-admin@plane.so"


@pytest.fixture
def instance(db):
    return Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid4()),
        current_version="1.0.0",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )


@pytest.fixture
def admin_client(session_client, create_user, instance):
    InstanceAdmin.objects.create(user=create_user, instance=instance)
    return session_client


def create_account(verified):
    return User.objects.create(email=EMAIL, username=uuid4().hex, is_email_verified=verified)


def is_admin(user):
    return InstanceAdmin.objects.filter(user=user).exists()


@pytest.mark.contract
@pytest.mark.django_db
class TestInstanceAdminNeedsVerifiedEmail:
    def test_api_refuses_unverified_account(self, admin_client):
        user = create_account(verified=False)

        response = admin_client.post(ADMINS_URL, {"email": EMAIL}, format="json")

        assert response.status_code == 400
        assert "not verified" in response.json()["error"]
        assert not is_admin(user)

    def test_api_adds_verified_account(self, admin_client):
        user = create_account(verified=True)

        response = admin_client.post(ADMINS_URL, {"email": EMAIL}, format="json")

        assert response.status_code == 201
        assert is_admin(user)

    @pytest.mark.parametrize("verified", [True, False])
    def test_api_reports_existing_admin(self, admin_client, instance, verified):
        user = create_account(verified=verified)
        InstanceAdmin.objects.create(user=user, instance=instance)

        response = admin_client.post(ADMINS_URL, {"email": EMAIL}, format="json")

        assert response.status_code == 400
        assert response.json()["error"] == "This account is already an instance admin."
