# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from unittest.mock import patch

import pytest
from rest_framework import status

from plane.db.models import WorkspaceMember, WorkspaceMemberInvite
from plane.tests.factories import UserFactory

APP_URL = "https://app.example.com"


@pytest.fixture
def send():
    with patch("plane.bgtasks.workspace_invitation_task.workspace_invitation.delay") as delay:
        yield delay


def _invite(client, workspace, email):
    url = f"/api/v1/workspaces/{workspace.slug}/invitations/"
    return client.post(url, {"email": email, "role": 15}, format="json")


@pytest.mark.contract
class TestPublicWorkspaceInvitationCreate:
    @pytest.mark.django_db
    def test_stores_a_token_and_queues_the_email(self, api_key_client, workspace, create_user, send, settings):
        settings.APP_BASE_URL = APP_URL

        response = _invite(api_key_client, workspace, " Invitee@Plane.so ")

        assert response.status_code == status.HTTP_201_CREATED
        invite = WorkspaceMemberInvite.objects.get(pk=response.data["id"])
        assert invite.token
        send.assert_called_once_with("invitee@plane.so", workspace.id, invite.token, APP_URL, create_user.email)
        assert invite.email == response.data["email"] == "invitee@plane.so"

    @pytest.mark.django_db
    def test_queues_the_email_for_a_long_valid_address(self, api_key_client, workspace, create_user, send, settings):
        settings.APP_BASE_URL = APP_URL
        email = f"{'a' * 64}@{'b' * 63}.com"

        response = _invite(api_key_client, workspace, email)

        assert response.status_code == status.HTTP_201_CREATED
        invite = WorkspaceMemberInvite.objects.get(pk=response.data["id"])
        send.assert_called_once_with(email, workspace.id, invite.token, APP_URL, create_user.email)

    @pytest.mark.django_db
    def test_refuses_an_active_member(self, api_key_client, workspace, send):
        member = UserFactory(email="member@plane.so")
        WorkspaceMember.objects.create(workspace=workspace, member=member, role=15)

        response = _invite(api_key_client, workspace, "Member@Plane.so")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not WorkspaceMemberInvite.objects.exists()
        send.assert_not_called()

    @pytest.mark.django_db
    @pytest.mark.parametrize("stored", ["invitee@plane.so", "Invitee@Plane.so"])
    def test_refuses_a_second_invite_whatever_the_case(self, api_key_client, workspace, send, stored):
        WorkspaceMemberInvite.objects.create(workspace=workspace, email=stored, token="t", role=15)

        response = _invite(api_key_client, workspace, "INVITEE@plane.so")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert WorkspaceMemberInvite.objects.count() == 1
        send.assert_not_called()
