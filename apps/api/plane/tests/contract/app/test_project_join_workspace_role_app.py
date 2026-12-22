# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Accepting a project invite (``ProjectJoinEndpoint.post``) sets the workspace
role of a deactivated workspace membership from the invite, capped at member
like a new joiner's. An active workspace membership is left as it is.
"""

import uuid

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Project, ProjectMemberInvite, User, WorkspaceMember

ADMIN = 20
MEMBER = 15
GUEST = 5


@pytest.fixture
def project(db, workspace):
    return Project.objects.create(name="Invited Project", identifier="INV", workspace=workspace)


@pytest.fixture
def invitee(db):
    return User.objects.create(email="invitee@plane.so", username="invitee", first_name="invitee")


def _accept(user, project, role):
    invite = ProjectMemberInvite.objects.create(project=project, email=user.email, token=uuid.uuid4().hex, role=role)
    client = APIClient()
    client.force_authenticate(user=user)
    return client.post(
        f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/join/{invite.id}/",
        {"token": invite.token, "accepted": True},
        format="json",
    )


@pytest.mark.contract
@pytest.mark.django_db
class TestProjectJoinWorkspaceRole:
    def test_deactivated_workspace_admin_rejoins_with_invite_role(self, workspace, project, invitee):
        membership = WorkspaceMember.objects.create(workspace=workspace, member=invitee, role=ADMIN, is_active=False)

        response = _accept(invitee, project, GUEST)

        assert response.status_code == status.HTTP_200_OK
        membership.refresh_from_db()
        assert membership.is_active is True
        assert membership.role == GUEST

    def test_deactivated_workspace_member_rejoin_role_is_capped_at_member(self, workspace, project, invitee):
        membership = WorkspaceMember.objects.create(workspace=workspace, member=invitee, role=ADMIN, is_active=False)

        response = _accept(invitee, project, ADMIN)

        assert response.status_code == status.HTTP_200_OK
        membership.refresh_from_db()
        assert membership.is_active is True
        assert membership.role == MEMBER

    def test_active_workspace_member_role_is_unchanged(self, workspace, project, invitee):
        membership = WorkspaceMember.objects.create(workspace=workspace, member=invitee, role=ADMIN, is_active=True)

        response = _accept(invitee, project, GUEST)

        assert response.status_code == status.HTTP_200_OK
        membership.refresh_from_db()
        assert membership.is_active is True
        assert membership.role == ADMIN

    def test_new_user_gets_workspace_role_capped_at_member(self, workspace, project, invitee):
        response = _accept(invitee, project, ADMIN)

        assert response.status_code == status.HTTP_200_OK
        membership = WorkspaceMember.objects.get(workspace=workspace, member=invitee)
        assert membership.is_active is True
        assert membership.role == MEMBER
