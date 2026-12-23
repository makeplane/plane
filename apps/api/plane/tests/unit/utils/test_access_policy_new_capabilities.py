# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The ten capabilities added on 2026-12-23: their baseline, and the delete split."""

import importlib

import pytest
from django.apps import apps as django_apps

from plane.db.models import InstanceAccessPolicy, WorkspaceAccessPolicy
from plane.db.models.project import ROLE
from plane.utils.access_policy import CAPABILITIES, baseline_allowed

ADMIN, MANAGER, MEMBER, GUEST = ROLE.ADMIN.value, ROLE.MANAGER.value, ROLE.MEMBER.value, ROLE.GUEST.value

# (code, admin, manager, member, guest) -- today's behaviour, as in the design doc.
EXPECTED = [
    ("cycle.delete", True, True, False, False),
    ("module.delete", True, True, False, False),
    ("work_item.archive", True, True, True, False),
    ("page.create", True, True, True, False),
    ("label.manage", True, False, False, False),
    ("state.manage", True, False, False, False),
    ("estimate.manage", True, False, False, False),
    ("project.members.manage", True, False, False, False),
    ("team.manage", True, False, False, False),
    ("data.export", True, True, True, False),
]


@pytest.mark.unit
@pytest.mark.parametrize("code,admin,manager,member,guest", EXPECTED)
def test_new_capability_baseline(code, admin, manager, member, guest):
    assert code in CAPABILITIES
    assert [baseline_allowed(code, role) for role in (ADMIN, MANAGER, MEMBER, GUEST)] == [admin, manager, member, guest]


@pytest.mark.django_db
def test_delete_split_copies_stored_rows(workspace):
    InstanceAccessPolicy.objects.create(capability="work_item.delete", role=MANAGER, allowed=False)
    WorkspaceAccessPolicy.objects.create(
        workspace=workspace, capability="work_item.delete", role=MANAGER, allowed=False
    )
    migration = importlib.import_module("plane.db.migrations.0161_split_delete_capability")

    migration.copy_delete_rows(django_apps, None)
    migration.copy_delete_rows(django_apps, None)  # running twice adds nothing

    for code in ("cycle.delete", "module.delete"):
        assert InstanceAccessPolicy.objects.get(capability=code, role=MANAGER).allowed is False
        assert WorkspaceAccessPolicy.objects.get(workspace=workspace, capability=code, role=MANAGER).allowed is False
