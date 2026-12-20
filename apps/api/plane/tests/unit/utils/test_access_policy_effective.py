# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Effective rule: instance ceiling AND workspace restriction, admin floor, flag off = baseline (Task 4)."""

import pytest

from plane.db.models import InstanceAccessPolicy, User, Workspace, WorkspaceAccessPolicy
from plane.db.models.project import ROLE
from plane.utils import access_policy
from plane.utils.access_policy import CAPABILITIES, Capability, effective_allowed, effective_map

DELETE = Capability.WORK_ITEM_DELETE  # baseline: admin and manager yes, member and guest no


@pytest.fixture
def workspace(db):
    owner = User.objects.create(email="owner-effective@example.com", first_name="O", last_name="E")
    return Workspace.objects.create(name="Effective WS", slug="effective-ws", owner=owner)


@pytest.fixture
def flag_on(monkeypatch):
    monkeypatch.setattr(access_policy, "has_feature", lambda workspace, code: True)


@pytest.fixture
def flag_off(monkeypatch):
    monkeypatch.setattr(access_policy, "has_feature", lambda workspace, code: False)


def _instance(capability, role, allowed):
    InstanceAccessPolicy.objects.create(capability=capability, role=role, allowed=allowed)


def _workspace_row(workspace, capability, role, allowed):
    WorkspaceAccessPolicy.objects.create(workspace=workspace, capability=capability, role=role, allowed=allowed)


@pytest.mark.unit
@pytest.mark.django_db
def test_flag_off_ignores_rows_and_uses_baseline(workspace, flag_off):
    _instance(DELETE, ROLE.MEMBER.value, True)
    _workspace_row(workspace, DELETE, ROLE.MEMBER.value, True)
    assert effective_allowed(workspace, DELETE, ROLE.MEMBER.value, manager_enabled=True) is False


@pytest.mark.unit
@pytest.mark.django_db
def test_flag_on_without_rows_is_baseline(workspace, flag_on):
    assert effective_allowed(workspace, DELETE, ROLE.MEMBER.value, manager_enabled=True) is False
    assert effective_allowed(workspace, DELETE, ROLE.MANAGER.value, manager_enabled=True) is True


@pytest.mark.unit
@pytest.mark.django_db
def test_instance_row_sets_the_ceiling(workspace, flag_on):
    _instance(DELETE, ROLE.MEMBER.value, True)
    assert effective_allowed(workspace, DELETE, ROLE.MEMBER.value, manager_enabled=True) is True
    _instance(DELETE, ROLE.MANAGER.value, False)
    assert effective_allowed(workspace, DELETE, ROLE.MANAGER.value, manager_enabled=True) is False


@pytest.mark.unit
@pytest.mark.django_db
def test_workspace_restricts_but_never_exceeds_ceiling(workspace, flag_on):
    # Workspace true with no instance row (baseline no) must not grant.
    _workspace_row(workspace, DELETE, ROLE.MEMBER.value, True)
    assert effective_allowed(workspace, DELETE, ROLE.MEMBER.value, manager_enabled=True) is False

    # Instance true, workspace false: restricted.
    _instance(DELETE, ROLE.MEMBER.value, True)
    WorkspaceAccessPolicy.objects.filter(workspace=workspace, capability=DELETE).update(allowed=False)
    assert effective_allowed(workspace, DELETE, ROLE.MEMBER.value, manager_enabled=True) is False

    # Instance false, workspace true: still refused.
    WorkspaceAccessPolicy.objects.filter(workspace=workspace, capability=DELETE).update(allowed=True)
    InstanceAccessPolicy.objects.filter(capability=DELETE, role=ROLE.MEMBER.value).update(allowed=False)
    assert effective_allowed(workspace, DELETE, ROLE.MEMBER.value, manager_enabled=True) is False


@pytest.mark.unit
@pytest.mark.django_db
def test_admin_is_always_allowed(workspace, flag_on):
    _instance(DELETE, ROLE.ADMIN.value, False)
    assert effective_allowed(workspace, DELETE, ROLE.ADMIN.value, manager_enabled=True) is True


@pytest.mark.unit
@pytest.mark.django_db
def test_manager_flag_off_acts_as_member(workspace, flag_on):
    _instance(DELETE, ROLE.MANAGER.value, True)
    assert effective_allowed(workspace, DELETE, ROLE.MANAGER.value, manager_enabled=False) is False
    assert effective_allowed(workspace, DELETE, ROLE.MANAGER.value, manager_enabled=True) is True


@pytest.mark.unit
@pytest.mark.django_db
def test_effective_map_covers_every_capability(workspace, flag_on):
    mapping = effective_map(workspace, ROLE.MEMBER.value, manager_enabled=True)
    assert set(mapping.keys()) == set(CAPABILITIES)
    assert mapping[DELETE] is False
