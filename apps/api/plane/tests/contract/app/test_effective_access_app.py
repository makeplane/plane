# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What the web app asks before showing a control: the caller's effective capabilities.

``enabled`` tells the web whether the matrix applies at all. While it is off the web keeps its
own role checks and ignores the map.
"""

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    InstanceAccessPolicy,
    Project,
    ProjectMember,
    User,
    WorkspaceAccessPolicy,
    WorkspaceMember,
)
from plane.utils import access_policy, project_roles
from plane.utils.access_policy import CAPABILITIES, Capability

ADMIN, MANAGER, MEMBER, GUEST = 20, 18, 15, 5


@pytest.fixture
def matrix_on(monkeypatch):
    monkeypatch.setattr(access_policy, "has_feature", lambda workspace, code: True)


@pytest.fixture
def matrix_off(monkeypatch):
    monkeypatch.setattr(access_policy, "has_feature", lambda workspace, code: False)


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Eff", identifier="EF", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=ADMIN)
    return project


def _join(workspace, project, name, project_role, workspace_role=MEMBER):
    user = User.objects.create(email=f"{name}-eff@plane.so", username=f"{name}-eff", display_name=name)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=workspace_role)
    if project_role is not None:
        ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=project_role)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _url(project):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/access/effective/"


def _workspace_url(workspace):
    return f"/api/workspaces/{workspace.slug}/access/effective/"


@pytest.mark.contract
class TestProjectEffectiveAccess:
    def test_answers_every_capability_for_the_project_role(self, matrix_on, workspace, project):
        response = _join(workspace, project, "member", MEMBER).get(_url(project))

        assert response.status_code == status.HTTP_200_OK
        assert response.data["enabled"] is True
        assert set(response.data["capabilities"]) == set(CAPABILITIES)
        assert response.data["capabilities"][Capability.WORK_ITEM_ARCHIVE] is True
        assert response.data["capabilities"][Capability.LABEL_MANAGE] is False

    def test_a_grant_shows_in_the_answer(self, matrix_on, workspace, project):
        InstanceAccessPolicy.objects.create(capability=Capability.LABEL_MANAGE, role=MEMBER, allowed=True)

        response = _join(workspace, project, "member", MEMBER).get(_url(project))

        assert response.data["capabilities"][Capability.LABEL_MANAGE] is True

    def test_a_restriction_shows_in_the_answer(self, matrix_on, workspace, project):
        WorkspaceAccessPolicy.objects.create(
            workspace=workspace, capability=Capability.WORK_ITEM_ARCHIVE, role=MEMBER, allowed=False
        )

        response = _join(workspace, project, "member", MEMBER).get(_url(project))

        assert response.data["capabilities"][Capability.WORK_ITEM_ARCHIVE] is False

    def test_a_restricted_guest_is_granted_no_role_capability(self, matrix_on, workspace, project):
        InstanceAccessPolicy.objects.create(capability=Capability.LABEL_MANAGE, role=GUEST, allowed=True)

        response = _join(workspace, project, "guest", GUEST, GUEST).get(_url(project))

        assert response.data["capabilities"][Capability.LABEL_MANAGE] is False
        assert response.data["capabilities"][Capability.INTAKE_WITHDRAW_OWN] is True

    def test_says_so_when_the_matrix_is_off(self, matrix_off, workspace, project):
        response = _join(workspace, project, "member", MEMBER).get(_url(project))

        assert response.data["enabled"] is False

    def test_says_whether_the_manager_role_is_in_the_plan(self, matrix_on, monkeypatch, workspace, project):
        monkeypatch.setattr(project_roles, "project_manager_role_rejection", lambda workspace: {"error": "no"})

        response = _join(workspace, project, "member", MEMBER).get(_url(project))

        assert response.data["manager_role_enabled"] is False

    def test_is_refused_to_someone_outside_the_project(self, matrix_on, workspace, project):
        response = _join(workspace, project, "outsider", None).get(_url(project))

        assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.contract
class TestWorkspaceEffectiveAccess:
    def test_says_when_the_matrix_applies(self, matrix_on, workspace, project):
        response = _join(workspace, project, "member", None).get(_workspace_url(workspace))

        assert response.data["enabled"] is True

    def test_says_when_the_matrix_is_off(self, matrix_off, workspace, project):
        response = _join(workspace, project, "member", None).get(_workspace_url(workspace))

        assert response.data["enabled"] is False
