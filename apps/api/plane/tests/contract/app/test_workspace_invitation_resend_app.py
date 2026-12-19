# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
``POST /api/workspaces/<slug>/invitations/<pk>/resend/`` queues the same
invitation email again for a pending invite. It refuses an invite that was
already accepted or declined, and a role higher than the requester's own.
"""

from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.cache.backends.locmem import LocMemCache
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from plane.app.views.workspace.invite import WorkspaceInvitationResendThrottle
from plane.bgtasks.workspace_invitation_task import workspace_invitation
from plane.db.models import WorkspaceMember, WorkspaceMemberInvite
from plane.tests.factories import UserFactory


def _url(slug, pk):
    return f"/api/workspaces/{slug}/invitations/{pk}/resend/"


@pytest.fixture
def member_client(workspace):
    user = UserFactory(username="resend-member")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def guest_client(workspace):
    user = UserFactory(username="resend-guest")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=5, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def invite(workspace):
    return WorkspaceMemberInvite.objects.create(workspace=workspace, email="invitee@plane.so", token="t", role=15)


@pytest.mark.contract
@pytest.mark.django_db
class TestWorkspaceInvitationResend:
    def test_admin_resends_the_existing_invite(self, session_client, workspace, invite, create_user):
        with patch("plane.app.views.workspace.invite.workspace_invitation.delay") as send:
            response = session_client.post(_url(workspace.slug, invite.id))

        assert response.status_code == status.HTTP_200_OK
        send.assert_called_once_with(
            invite.email, workspace.id, invite.token, send.call_args.args[3], create_user.email
        )
        assert WorkspaceMemberInvite.objects.filter(pk=invite.id, token="t").exists()

    def test_member_can_resend_an_invite_within_own_role(self, member_client, workspace, invite):
        with patch("plane.app.views.workspace.invite.workspace_invitation.delay") as send:
            response = member_client.post(_url(workspace.slug, invite.id))

        assert response.status_code == status.HTTP_200_OK
        send.assert_called_once()

    def test_member_cannot_resend_a_higher_role(self, member_client, workspace):
        admin_invite = WorkspaceMemberInvite.objects.create(
            workspace=workspace, email="new-admin@plane.so", token="admin-token", role=20
        )

        with patch("plane.app.views.workspace.invite.workspace_invitation.delay") as send:
            response = member_client.post(_url(workspace.slug, admin_invite.id))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        send.assert_not_called()

    def test_responded_invite_is_not_resent(self, session_client, workspace, invite):
        invite.responded_at = timezone.now()
        invite.save(update_fields=["responded_at"])

        with patch("plane.app.views.workspace.invite.workspace_invitation.delay") as send:
            response = session_client.post(_url(workspace.slug, invite.id))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        send.assert_not_called()

    def test_missing_invite_is_not_found(self, session_client, workspace):
        response = session_client.post(_url(workspace.slug, uuid4()))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_guest_cannot_resend(self, guest_client, workspace, invite):
        with patch("plane.app.views.workspace.invite.workspace_invitation.delay") as send:
            response = guest_client.post(_url(workspace.slug, invite.id))

        assert response.status_code == status.HTTP_403_FORBIDDEN
        send.assert_not_called()

    def test_repeated_resend_of_one_invite_is_throttled(
        self, session_client, member_client, workspace, invite, monkeypatch
    ):
        cache = LocMemCache(f"resend-throttle-{uuid4().hex}", {})
        monkeypatch.setattr(SimpleRateThrottle, "cache", cache)
        monkeypatch.setattr(WorkspaceInvitationResendThrottle, "rate", "1/hour")

        with patch("plane.app.views.workspace.invite.workspace_invitation.delay") as send:
            first = session_client.post(_url(workspace.slug, invite.id))
            second = session_client.post(_url(workspace.slug, invite.id))
            other_caller = member_client.post(_url(workspace.slug, invite.id))

        assert first.status_code == status.HTTP_200_OK
        assert second.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert other_caller.status_code == status.HTTP_200_OK
        assert send.call_count == 2

    def test_email_task_writes_only_the_message(self, workspace, invite, create_user):
        saved = []
        real_save = WorkspaceMemberInvite.save

        def spy(self, *args, **kwargs):
            saved.append(kwargs.get("update_fields"))
            return real_save(self, *args, **kwargs)

        with patch.object(WorkspaceMemberInvite, "save", spy):
            workspace_invitation(invite.email, str(workspace.id), invite.token, "http://localhost", create_user.email)

        assert ["message", "updated_at"] in saved
        invite.refresh_from_db()
        assert invite.role == 15
