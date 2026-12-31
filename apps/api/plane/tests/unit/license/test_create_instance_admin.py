# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit tests for the create_instance_admin command."""

from uuid import uuid4

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from plane.db.models import User
from plane.license.models import Instance, InstanceAdmin

EMAIL = "new-admin@plane.so"


def create_instance():
    return Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid4()),
        current_version="1.0.0",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )


def create_account(verified):
    return User.objects.create(email=EMAIL, username=uuid4().hex, is_email_verified=verified)


@pytest.mark.unit
@pytest.mark.django_db
class TestCreateInstanceAdmin:
    def test_refuses_unverified_account(self):
        create_instance()
        create_account(verified=False)

        with pytest.raises(CommandError, match="not verified.*--force"):
            call_command("create_instance_admin", EMAIL)

        assert not InstanceAdmin.objects.exists()

    @pytest.mark.parametrize(("verified", "flags"), [(True, []), (False, ["--force"])])
    def test_adds_verified_or_forced_account(self, verified, flags):
        instance = create_instance()
        user = create_account(verified=verified)

        call_command("create_instance_admin", EMAIL, *flags)

        assert InstanceAdmin.objects.filter(user=user, instance=instance).exists()

    @pytest.mark.parametrize("verified", [True, False])
    @pytest.mark.parametrize("flags", [[], ["--force"]])
    def test_reports_existing_admin(self, verified, flags):
        InstanceAdmin.objects.create(user=create_account(verified=verified), instance=create_instance())

        with pytest.raises(CommandError, match="already an instance admin"):
            call_command("create_instance_admin", EMAIL, *flags)

    def test_uses_the_same_instance_as_god_mode(self):
        create_instance()
        create_instance()
        user = create_account(verified=True)

        call_command("create_instance_admin", EMAIL)

        assert InstanceAdmin.objects.get(user=user).instance == Instance.objects.first()
