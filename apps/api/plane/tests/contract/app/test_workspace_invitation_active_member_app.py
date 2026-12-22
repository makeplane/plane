# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Workspace invitations and existing memberships: an active member is not invited
again whatever the letter case of the email, and accepting an invitation leaves
the role of an active membership as it is. A deactivated membership comes back
with the invitation's role.
"""

from unittest.mock import patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import WorkspaceMember, WorkspaceMemberInvite
from plane.tests.factories import UserFactory

ADMIN = 20
MEMBER = 15
GUEST = 5


@pytest.fixture
def member_user(db):
    return UserFactory(email="member@plane.so", is_email_verified=True)


def _accept_with_token(client, invite):
    return client.post(
        f"/api/workspaces/{invite.workspace.slug}/invitations/{invite.id}/join/",
        {"token": invite.token, "accepted": True},
        format="json",
    )


def _accept_from_list(client, invite):
    return client.post("/api/users/me/workspaces/invitations/", {"invitations": [str(invite.id)]}, format="json")


@pytest.mark.contract
@pytest.mark.django_db
class TestWorkspaceInvitationActiveMember:
    @pytest.mark.parametrize("email", ["member@plane.so", "Member@Plane.so"])
    def test_active_member_is_not_invited_again(self, session_client, workspace, member_user, email):
        WorkspaceMember.objects.create(workspace=workspace, member=member_user, role=MEMBER)

        with patch("plane.app.views.workspace.invite.workspace_invitation.delay") as send:
            response = session_client.post(
                f"/api/workspaces/{workspace.slug}/invitations/",
                {"emails": [{"email": email, "role": GUEST}]},
                format="json",
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["error"] == "Some users are already member of workspace"
        assert response.data["error_code"] == 4803
        assert not WorkspaceMemberInvite.objects.filter(workspace=workspace).exists()
        send.assert_not_called()

    @pytest.mark.parametrize("accept", [_accept_with_token, _accept_from_list])
    @pytest.mark.parametrize(
        ("current_role", "is_active", "invite_role", "expected_role"),
        [
            (ADMIN, True, GUEST, ADMIN),
            (GUEST, True, MEMBER, GUEST),
            (ADMIN, False, GUEST, GUEST),
        ],
    )
    def test_accept_changes_the_role_of_deactivated_memberships_only(
        self, workspace, member_user, accept, current_role, is_active, invite_role, expected_role
    ):
        membership = WorkspaceMember.objects.create(
            workspace=workspace, member=member_user, role=current_role, is_active=is_active
        )
        invite = WorkspaceMemberInvite.objects.create(
            workspace=workspace, email=member_user.email, token="invite-token", role=invite_role
        )
        client = APIClient()
        client.force_authenticate(user=member_user)

        response = accept(client, invite)

        assert status.is_success(response.status_code)
        membership.refresh_from_db()
        assert membership.is_active is True
        assert membership.role == expected_role
        assert not WorkspaceMemberInvite.objects.filter(pk=invite.pk).exists()
