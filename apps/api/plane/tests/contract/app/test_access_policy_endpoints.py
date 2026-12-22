# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Workspace restriction and effective capabilities of the role access matrix (role-access-control, Task 7)."""

import pytest
from rest_framework import status

from plane.db.models import InstanceAccessPolicy, WorkspaceAccessPolicy, WorkspaceMember
from plane.tests.factories import UserFactory, WorkspaceMemberFactory
from plane.utils import access_policy

ADMIN, MEMBER = 20, 15
CAP = "work_item.delete"


@pytest.fixture
def flag_on(monkeypatch):
    monkeypatch.setattr(access_policy, "has_feature", lambda workspace, code: True)


@pytest.fixture
def flag_off(monkeypatch):
    monkeypatch.setattr(access_policy, "has_feature", lambda workspace, code: False)


@pytest.fixture
def member(workspace):
    user = UserFactory()
    WorkspaceMemberFactory(workspace=workspace, member=user, role=MEMBER)
    return user


def _url(workspace):
    return f"/api/workspaces/{workspace.slug}/access-policy/"


def _effective_url(workspace):
    return f"/api/workspaces/{workspace.slug}/access/effective/"


def _row(rows, capability, role):
    return next(r for r in rows if r["capability"] == capability and r["role"] == role)


@pytest.mark.contract
@pytest.mark.django_db
def test_workspace_admin_restricts_a_member_within_the_ceiling(api_client, create_user, workspace, flag_on):
    api_client.force_authenticate(user=create_user)
    body = {"rows": [{"capability": CAP, "role": MEMBER, "allowed": False}]}
    response = api_client.put(_url(workspace), body, format="json")
    assert response.status_code == status.HTTP_200_OK, response.data
    assert WorkspaceAccessPolicy.objects.get(workspace=workspace, capability=CAP, role=MEMBER).allowed is False


@pytest.mark.contract
@pytest.mark.django_db
def test_workspace_cannot_exceed_the_instance_ceiling(api_client, create_user, workspace, flag_on):
    # Review Focus 2: the instance has closed the row, so the workspace cannot open it.
    InstanceAccessPolicy.objects.create(capability=CAP, role=MEMBER, allowed=False)
    api_client.force_authenticate(user=create_user)
    body = {"rows": [{"capability": CAP, "role": MEMBER, "allowed": True}]}
    response = api_client.put(_url(workspace), body, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert not WorkspaceAccessPolicy.objects.filter(workspace=workspace, capability=CAP, role=MEMBER).exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_workspace_cannot_restrict_the_admin_row(api_client, create_user, workspace, flag_on):
    api_client.force_authenticate(user=create_user)
    body = {"rows": [{"capability": CAP, "role": ADMIN, "allowed": False}]}
    response = api_client.put(_url(workspace), body, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
@pytest.mark.django_db
def test_member_cannot_put_the_workspace_policy(api_client, member, workspace, flag_on):
    api_client.force_authenticate(user=member)
    body = {"rows": [{"capability": CAP, "role": MEMBER, "allowed": False}]}
    response = api_client.put(_url(workspace), body, format="json")
    assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.contract
@pytest.mark.django_db
def test_flag_off_refuses_the_workspace_policy_without_a_500(api_client, create_user, workspace, flag_off):
    # Review Focus 3: the plan lacks the matrix, so nothing is stored and the caller is told why.
    api_client.force_authenticate(user=create_user)
    body = {"rows": [{"capability": CAP, "role": MEMBER, "allowed": False}]}
    response = api_client.put(_url(workspace), body, format="json")
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert not WorkspaceAccessPolicy.objects.filter(workspace=workspace).exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_effective_endpoint_reports_the_baseline_for_a_member(api_client, member, workspace, flag_on):
    api_client.force_authenticate(user=member)
    response = api_client.get(_effective_url(workspace))
    assert response.status_code == status.HTTP_200_OK
    assert response.data["capabilities"][CAP] is False


@pytest.mark.contract
@pytest.mark.django_db
def test_effective_endpoint_respects_the_ceiling_and_the_restriction(api_client, member, workspace, flag_on):
    InstanceAccessPolicy.objects.create(capability=CAP, role=MEMBER, allowed=True)
    WorkspaceAccessPolicy.objects.create(workspace=workspace, capability=CAP, role=MEMBER, allowed=False)
    api_client.force_authenticate(user=member)
    response = api_client.get(_effective_url(workspace))
    # The instance opened it, the workspace closed it again: the restriction wins.
    assert response.data["capabilities"][CAP] is False


@pytest.mark.contract
@pytest.mark.django_db
def test_effective_endpoint_refuses_a_non_member(api_client, workspace, flag_on):
    outsider = UserFactory()
    assert not WorkspaceMember.objects.filter(workspace=workspace, member=outsider).exists()
    api_client.force_authenticate(user=outsider)
    response = api_client.get(_effective_url(workspace))
    assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.contract
@pytest.mark.django_db
def test_get_policy_reports_the_flag_and_the_ceiling(api_client, create_user, workspace, flag_on):
    InstanceAccessPolicy.objects.create(capability=CAP, role=MEMBER, allowed=False)
    api_client.force_authenticate(user=create_user)
    response = api_client.get(_url(workspace))
    assert response.status_code == status.HTTP_200_OK
    assert response.data["enabled"] is True
    assert _row(response.data["rows"], CAP, MEMBER)["ceiling"] is False
