# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
An invitation can name the invitee's job role (one of the workspace's Roles). The role is
optional, must belong to the same workspace, and is copied onto the member when they join.
"""

import uuid
from unittest.mock import patch

import pytest
from rest_framework import status

from plane.authentication.utils.workspace_project_join import process_workspace_project_invitations
from plane.db.models import User, Workspace, WorkspaceMember, WorkspaceMemberInvite, WorkspaceRole

INVITEE = "designer@plane.so"
MEMBER = 15


@pytest.fixture(autouse=True)
def no_mail():
    with patch("plane.app.views.workspace.invite.workspace_invitation.delay"):
        yield


@pytest.fixture
def designer_role(workspace):
    return WorkspaceRole.objects.create(workspace=workspace, title="Designer")


def _invite(client, workspace, **entry):
    return client.post(
        f"/api/workspaces/{workspace.slug}/invitations/",
        {"emails": [{"email": INVITEE, "role": MEMBER, **entry}]},
        format="json",
    )


@pytest.mark.contract
@pytest.mark.django_db
class TestInvitationJobRole:
    def test_invitation_stores_the_workspace_role(self, session_client, workspace, designer_role):
        response = _invite(session_client, workspace, workspace_role=str(designer_role.id))

        assert response.status_code in (status.HTTP_200_OK, status.HTTP_201_CREATED)
        invite = WorkspaceMemberInvite.objects.get(workspace=workspace, email=INVITEE)
        assert invite.workspace_role_id == designer_role.id

    def test_role_is_optional(self, session_client, workspace):
        response = _invite(session_client, workspace)

        assert response.status_code in (status.HTTP_200_OK, status.HTTP_201_CREATED)
        invite = WorkspaceMemberInvite.objects.get(workspace=workspace, email=INVITEE)
        assert invite.workspace_role_id is None

    def test_role_from_another_workspace_is_refused(self, session_client, workspace, create_user):
        other = Workspace.objects.create(name="Other", owner=create_user, slug="other-job-role")
        foreign_role = WorkspaceRole.objects.create(workspace=other, title="Foreign")

        response = _invite(session_client, workspace, workspace_role=str(foreign_role.id))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not WorkspaceMemberInvite.objects.filter(workspace=workspace, email=INVITEE).exists()

    def test_unknown_role_id_is_refused(self, session_client, workspace):
        response = _invite(session_client, workspace, workspace_role=str(uuid.uuid4()))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not WorkspaceMemberInvite.objects.filter(workspace=workspace, email=INVITEE).exists()

    def test_malformed_role_id_is_refused(self, session_client, workspace):
        response = _invite(session_client, workspace, workspace_role="not-a-uuid")

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_members_list_returns_each_members_job_role(self, session_client, workspace, designer_role):
        user = User.objects.create(email="holder@plane.so", username="holder", display_name="holder")
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=MEMBER, workspace_role=designer_role)

        response = session_client.get(f"/api/workspaces/{workspace.slug}/members/")

        assert response.status_code == status.HTTP_200_OK
        assert str(designer_role.id) in [str(row.get("workspace_role")) for row in response.data]

    def test_joining_copies_the_role_onto_the_member(self, workspace, designer_role):
        user = User.objects.create(email=INVITEE, username="designer", display_name="designer")
        WorkspaceMemberInvite.objects.create(
            workspace=workspace,
            email=INVITEE,
            token="t",
            role=MEMBER,
            accepted=True,
            workspace_role=designer_role,
        )

        with patch("plane.authentication.utils.workspace_project_join.invalidate_cache_directly"):
            process_workspace_project_invitations(user)

        membership = WorkspaceMember.objects.get(workspace=workspace, member=user)
        assert membership.workspace_role_id == designer_role.id
        assert membership.role == MEMBER
