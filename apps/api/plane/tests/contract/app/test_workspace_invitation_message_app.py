# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
The rendered invitation email, which carries the accept link and its token, is
sent to the invitee but not stored on the invitation or returned by the
invitation endpoints to Members or on the public join page.
"""

from importlib import import_module

import pytest
from django.apps import apps
from django.core import mail
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from plane.bgtasks.workspace_invitation_task import workspace_invitation
from plane.db.models import WorkspaceMember, WorkspaceMemberInvite
from plane.tests.factories import UserFactory

INVITE_TOKEN = "emailed-invite-token-value"
STORED_MESSAGE = f"Join us: http://testserver/workspace-invitations/?invitation_id=1&slug=s&token={INVITE_TOKEN}"


@pytest.fixture
def member_client(workspace):
    user = UserFactory(username="invitations-member")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture(params=["sent", "stored"])
def invite(request, workspace, create_user):
    """An invitation either sent through the email task or stored with an older rendered email."""
    invite = WorkspaceMemberInvite.objects.create(
        workspace=workspace, email="invitee@plane.so", token=INVITE_TOKEN, role=15
    )
    if request.param == "stored":
        WorkspaceMemberInvite.objects.filter(pk=invite.pk).update(message=STORED_MESSAGE)
    else:
        workspace_invitation(invite.email, workspace.id, INVITE_TOKEN, "http://testserver", create_user.email)
        # The invitee still gets the accept link by email.
        assert len(mail.outbox) == 1
        assert f"token={INVITE_TOKEN}" in mail.outbox[0].body
        invite.refresh_from_db()
        assert invite.message is None
    return invite


@pytest.mark.contract
@pytest.mark.django_db
class TestWorkspaceInvitationMessage:
    def test_member_list_has_no_token(self, member_client, workspace, invite):
        response = member_client.get(f"/api/workspaces/{workspace.slug}/invitations/")

        assert response.status_code == status.HTTP_200_OK
        assert [row["email"] for row in response.data] == [invite.email]
        assert INVITE_TOKEN not in response.content.decode()

    def test_member_retrieve_has_no_token(self, member_client, workspace, invite):
        response = member_client.get(f"/api/workspaces/{workspace.slug}/invitations/{invite.id}/")

        assert response.status_code == status.HTTP_200_OK
        assert response.data["email"] == invite.email
        assert INVITE_TOKEN not in response.content.decode()

    def test_public_join_page_has_no_token(self, workspace, invite):
        response = APIClient().get(reverse("workspace-join", kwargs={"slug": workspace.slug, "pk": invite.id}))

        assert response.status_code == status.HTTP_200_OK
        assert INVITE_TOKEN not in response.content.decode()
        # Fields the join page reads.
        assert response.data["id"] == invite.id
        assert response.data["email"] == invite.email
        assert response.data["workspace"]["slug"] == workspace.slug
        assert response.data["workspace"]["name"] == workspace.name
        assert response.data["accepted"] is False
        assert response.data["responded_at"] is None

    def test_admin_still_gets_token_and_link(self, session_client, workspace, invite):
        response = session_client.get(f"/api/workspaces/{workspace.slug}/invitations/{invite.id}/")

        assert response.status_code == status.HTTP_200_OK
        assert response.data["token"] == INVITE_TOKEN
        assert f"token={INVITE_TOKEN}" in response.data["invite_link"]


@pytest.mark.unit
@pytest.mark.django_db
def test_migration_clears_stored_invitation_emails(workspace):
    stored = WorkspaceMemberInvite.objects.create(
        workspace=workspace, email="stored@plane.so", token=INVITE_TOKEN, message=STORED_MESSAGE
    )
    other = WorkspaceMemberInvite.objects.create(
        workspace=workspace, email="other@plane.so", token="other-token", message="See you there"
    )

    import_module("plane.db.migrations.0126_clear_workspace_invitation_message").clear_workspace_invitation_message(
        apps, None
    )

    stored.refresh_from_db()
    other.refresh_from_db()
    assert stored.message is None
    assert other.message == "See you there"
