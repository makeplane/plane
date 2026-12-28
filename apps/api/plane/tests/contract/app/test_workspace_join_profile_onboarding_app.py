# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Accepting a workspace invitation through the direct invite link stores the
workspace and onboarding progress on the invitee's profile. Without this, a
newly registered user is left stuck on the onboarding screen.
"""

from unittest.mock import patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Profile, User, WorkspaceMember, WorkspaceMemberInvite

INVITE_TOKEN = "direct-invite-token"


@pytest.fixture
def invitee(db):
    return User.objects.create(email="invitee@plane.so", username="invitee", first_name="Invitee")


@pytest.fixture
def invite(workspace, invitee):
    return WorkspaceMemberInvite.objects.create(
        workspace=workspace,
        email=invitee.email,
        token=INVITE_TOKEN,
        role=15,
    )


def _accept_invite(user, invite):
    client = APIClient()
    client.force_authenticate(user=user)
    return client.post(
        f"/api/workspaces/{invite.workspace.slug}/invitations/{invite.id}/join/",
        {"token": INVITE_TOKEN, "accepted": True},
        format="json",
    )


@pytest.mark.contract
@pytest.mark.django_db
class TestWorkspaceJoinProfileOnboarding:
    def test_direct_invite_join_updates_profile_and_completes_onboarding(self, invitee, invite):
        profile = Profile.objects.create(
            user=invitee,
            onboarding_step={
                "profile_complete": True,
                "workspace_create": False,
                "workspace_invite": False,
                "workspace_join": False,
            },
        )

        response = _accept_invite(invitee, invite)

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.last_workspace_id == invite.workspace_id
        assert profile.onboarding_step["workspace_join"] is True
        assert profile.is_onboarded is True
        assert WorkspaceMember.objects.filter(workspace=invite.workspace, member=invitee, is_active=True).exists()
        assert not WorkspaceMemberInvite.objects.filter(pk=invite.id).exists()

    def test_direct_invite_join_keeps_onboarding_open_until_profile_is_complete(self, invitee, invite):
        profile = Profile.objects.create(
            user=invitee,
            onboarding_step={
                "profile_complete": False,
                "workspace_create": False,
                "workspace_invite": False,
                "workspace_join": False,
            },
        )

        response = _accept_invite(invitee, invite)

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.last_workspace_id == invite.workspace_id
        assert profile.onboarding_step["workspace_join"] is True
        assert profile.is_onboarded is False

    def test_direct_invite_join_preserves_existing_onboarding_steps(self, invitee, invite):
        profile = Profile.objects.create(
            user=invitee,
            is_onboarded=False,
            onboarding_step={
                "profile_complete": True,
                "workspace_create": True,
                "workspace_invite": False,
                "workspace_join": False,
            },
        )

        response = _accept_invite(invitee, invite)

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.onboarding_step == {
            "profile_complete": True,
            "workspace_create": True,
            "workspace_invite": False,
            "workspace_join": True,
        }
        assert profile.is_onboarded is True

    def test_direct_invite_join_creates_profile_when_missing(self, invitee, invite):
        assert not Profile.objects.filter(user=invitee).exists()

        response = _accept_invite(invitee, invite)

        assert response.status_code == status.HTTP_200_OK
        profile = Profile.objects.get(user=invitee)
        assert profile.last_workspace_id == invite.workspace_id
        assert profile.onboarding_step["workspace_join"] is True
        assert profile.is_onboarded is False

    def test_direct_invite_join_recovers_from_non_object_onboarding_steps(self, invitee, invite):
        profile = Profile.objects.create(user=invitee, onboarding_step=["legacy"])

        response = _accept_invite(invitee, invite)

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.last_workspace_id == invite.workspace_id
        assert profile.onboarding_step == {"workspace_join": True}
        assert profile.is_onboarded is False

    def test_direct_invite_join_rolls_back_when_profile_update_fails(self, invitee, invite):
        Profile.objects.create(user=invitee, onboarding_step={"profile_complete": True})

        with patch.object(Profile, "save", side_effect=RuntimeError("profile save failed")):
            with pytest.raises(RuntimeError, match="profile save failed"):
                _accept_invite(invitee, invite)

        invite.refresh_from_db()
        assert invite.responded_at is None
        assert invite.accepted is False
        assert WorkspaceMemberInvite.objects.filter(pk=invite.id).exists()
        assert not WorkspaceMember.objects.filter(workspace=invite.workspace, member=invitee).exists()
