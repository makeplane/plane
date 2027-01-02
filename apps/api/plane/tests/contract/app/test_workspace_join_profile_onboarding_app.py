# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Accepting a workspace invitation through the direct invite link stores the
workspace and onboarding progress on the invitee's profile. Without this, a
newly registered user is left stuck on the onboarding screen.
"""

import json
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


def _patch_profile(user, payload):
    client = APIClient()
    client.force_authenticate(user=user)
    return client.patch("/api/users/me/profile/", payload, format="json")


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.usefixtures("mock_celery")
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

    def test_direct_invite_join_dispatches_soft_delete_after_commit(
        self, invitee, invite, django_capture_on_commit_callbacks, mock_celery
    ):
        with django_capture_on_commit_callbacks(execute=True):
            response = _accept_invite(invitee, invite)
            mock_celery.assert_not_called()

        assert response.status_code == status.HTTP_200_OK
        mock_celery.assert_called_once_with(
            WorkspaceMemberInvite._meta.app_label,
            WorkspaceMemberInvite._meta.model_name,
            invite.pk,
        )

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
            response = _accept_invite(invitee, invite)

        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        invite.refresh_from_db()
        assert invite.responded_at is None
        assert invite.accepted is False
        assert WorkspaceMemberInvite.objects.filter(pk=invite.id).exists()
        assert not WorkspaceMember.objects.filter(workspace=invite.workspace, member=invitee).exists()

    def test_profile_patch_preserves_recorded_workspace_join(self, invitee):
        profile = Profile.objects.create(
            user=invitee,
            onboarding_step={
                "profile_complete": True,
                "workspace_create": False,
                "workspace_join": True,
            },
        )

        response = _patch_profile(
            invitee,
            {
                "onboarding_step": {
                    "profile_complete": True,
                    "workspace_create": True,
                    "workspace_join": False,
                }
            },
        )

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.onboarding_step == {
            "profile_complete": True,
            "workspace_create": True,
            "workspace_join": True,
        }

    def test_profile_patch_preserves_workspace_join_from_multipart_json(self, invitee):
        profile = Profile.objects.create(user=invitee, onboarding_step={"workspace_join": True})
        client = APIClient()
        client.force_authenticate(user=invitee)

        response = client.patch(
            "/api/users/me/profile/",
            {"onboarding_step": json.dumps({"workspace_join": False, "profile_complete": True})},
            format="multipart",
        )

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.onboarding_step == {"workspace_join": True, "profile_complete": True}

    def test_profile_patch_recovers_from_non_object_onboarding_steps(self, invitee):
        profile = Profile.objects.create(user=invitee, onboarding_step=["legacy"])

        response = _patch_profile(invitee, {"onboarding_step": {"profile_complete": True}})

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.onboarding_step == {"profile_complete": True}

    def test_tour_patch_does_not_overwrite_onboarding_fields(self, invitee):
        profile = Profile.objects.create(
            user=invitee,
            onboarding_step={"profile_complete": True, "workspace_join": False},
            is_onboarded=False,
        )
        original_save = Profile.save

        def save_stale_profile(instance, *args, **kwargs):
            Profile.objects.filter(pk=instance.pk).update(
                onboarding_step={"profile_complete": True, "workspace_join": True, "workspace_create": True},
                is_onboarded=True,
            )
            return original_save(instance, *args, **kwargs)

        client = APIClient()
        client.force_authenticate(user=invitee)
        with patch.object(Profile, "save", new=save_stale_profile):
            response = client.patch("/api/users/me/tour-completed/", {"is_tour_completed": True}, format="json")

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.is_tour_completed is True
        assert profile.onboarding_step == {
            "profile_complete": True,
            "workspace_join": True,
            "workspace_create": True,
        }
        assert profile.is_onboarded is True
