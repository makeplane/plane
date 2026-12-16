# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Accepting a workspace invitation with the emailed link makes the accepted
workspace the one the user lands in at the next sign-in, that is the
``last_workspace_id`` of their profile. Rejecting the invitation leaves it alone.
"""

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Profile, Workspace, WorkspaceMember, WorkspaceMemberInvite
from plane.tests.factories import UserFactory

INVITEE_EMAIL = "invitee@plane.so"


@pytest.fixture
def invite(workspace):
    return WorkspaceMemberInvite.objects.create(workspace=workspace, email=INVITEE_EMAIL, token="invite-token", role=15)


@pytest.fixture
def invitee():
    """A user who already works in another workspace, which is their last one."""
    user = UserFactory(email=INVITEE_EMAIL)
    other = Workspace.objects.create(name="Other Workspace", owner=user, slug="other-workspace")
    WorkspaceMember.objects.create(workspace=other, member=user, role=20)
    Profile.objects.update_or_create(user=user, defaults={"last_workspace_id": other.id})
    client = APIClient()
    client.force_authenticate(user=user)
    return user, other, client


def _join(client, workspace, invite, accepted):
    url = reverse("workspace-join", kwargs={"slug": workspace.slug, "pk": invite.id})
    return client.post(url, {"accepted": accepted, "token": invite.token}, format="json")


@pytest.mark.contract
@pytest.mark.django_db
class TestWorkspaceJoinLastWorkspace:
    def test_accepting_makes_the_accepted_workspace_the_last_one(self, workspace, invite, invitee):
        user, _, client = invitee

        response = _join(client, workspace, invite, accepted=True)

        assert response.status_code == status.HTTP_200_OK
        assert Profile.objects.get(user=user).last_workspace_id == workspace.id

    def test_accepting_creates_a_missing_profile(self, workspace, invite, invitee):
        user, _, client = invitee
        Profile.objects.filter(user=user).delete()

        response = _join(client, workspace, invite, accepted=True)

        assert response.status_code == status.HTTP_200_OK
        assert Profile.objects.get(user=user).last_workspace_id == workspace.id

    def test_rejecting_keeps_the_last_workspace(self, workspace, invite, invitee):
        user, other, client = invitee

        response = _join(client, workspace, invite, accepted=False)

        assert response.status_code == status.HTTP_200_OK
        assert Profile.objects.get(user=user).last_workspace_id == other.id
