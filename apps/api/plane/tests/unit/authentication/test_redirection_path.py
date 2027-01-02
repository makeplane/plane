# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Where a signed-in user without a workspace lands.

The invitations page lists nothing for an unverified email, so sending such a user there
left them on an empty page instead of the create-workspace flow.
"""

from uuid import uuid4

import pytest

from plane.authentication.utils.redirection_path import get_redirection_path
from plane.db.models import Profile, User, Workspace, WorkspaceMemberInvite


@pytest.fixture
def invitee(db):
    user = User.objects.create(email=f"invitee-{uuid4().hex[:8]}@plane.so", username=f"invitee-{uuid4().hex[:8]}")
    Profile.objects.update_or_create(user=user, defaults={"is_onboarded": True})
    return user


@pytest.fixture
def invite_for(db):
    def _invite(user):
        owner = User.objects.create(email=f"owner-{uuid4().hex[:8]}@plane.so", username=f"owner-{uuid4().hex[:8]}")
        workspace = Workspace.objects.create(name="Invites", slug=f"invites-{uuid4().hex[:8]}", owner=owner)
        return WorkspaceMemberInvite.objects.create(workspace=workspace, email=user.email, token=uuid4().hex)

    return _invite


@pytest.mark.unit
@pytest.mark.django_db
class TestRedirectionPathInvitations:
    def test_verified_user_with_an_invite_goes_to_invitations(self, invitee, invite_for):
        invitee.is_email_verified = True
        invitee.save()
        invite_for(invitee)

        assert get_redirection_path(invitee) == "invitations"

    def test_unverified_user_with_an_invite_goes_to_create_workspace(self, invitee, invite_for):
        invitee.is_email_verified = False
        invitee.save()
        invite_for(invitee)

        assert get_redirection_path(invitee) == "create-workspace"

    def test_user_without_invites_goes_to_create_workspace(self, invitee):
        invitee.is_email_verified = True
        invitee.save()

        assert get_redirection_path(invitee) == "create-workspace"
