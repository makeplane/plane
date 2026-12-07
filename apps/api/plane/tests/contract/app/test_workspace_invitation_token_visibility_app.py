# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Only workspace admins see an invitation's ``token`` and ``invite_link`` on
``/api/workspaces/<slug>/invitations/``. Members still list pending invitations
(email and role) and manage those up to their own role, as for ``create()``.
"""

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import WorkspaceMember, WorkspaceMemberInvite
from plane.tests.factories import UserFactory

ADMIN_INVITE_TOKEN = "admin-invite-token-value"
MEMBER_INVITE_TOKEN = "member-invite-token-value"
TOKEN_FIELDS = {"token", "invite_link"}


def _list_url(slug):
    return f"/api/workspaces/{slug}/invitations/"


def _detail_url(slug, pk):
    return f"/api/workspaces/{slug}/invitations/{pk}/"


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def member_client(workspace):
    user = UserFactory(username="invitations-member")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15, is_active=True)
    return _client(user)


@pytest.fixture
def admin_invite(workspace):
    return WorkspaceMemberInvite.objects.create(
        workspace=workspace, email="new-admin@plane.so", token=ADMIN_INVITE_TOKEN, role=20
    )


@pytest.fixture
def member_invite(workspace):
    return WorkspaceMemberInvite.objects.create(
        workspace=workspace, email="new-member@plane.so", token=MEMBER_INVITE_TOKEN, role=15
    )


def _assert_no_tokens(response):
    body = response.content.decode()
    assert ADMIN_INVITE_TOKEN not in body
    assert MEMBER_INVITE_TOKEN not in body


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.usefixtures("admin_invite", "member_invite", "mock_celery")
class TestWorkspaceInvitationTokenVisibility:
    def test_member_list_omits_tokens(self, member_client, workspace):
        response = member_client.get(_list_url(workspace.slug))

        assert response.status_code == status.HTTP_200_OK
        assert {row["email"] for row in response.data} == {"new-admin@plane.so", "new-member@plane.so"}
        for row in response.data:
            assert not TOKEN_FIELDS & set(row)
        _assert_no_tokens(response)

    def test_member_retrieve_omits_token(self, member_client, workspace, admin_invite):
        response = member_client.get(_detail_url(workspace.slug, admin_invite.id))

        assert response.status_code == status.HTTP_200_OK
        assert response.data["role"] == 20
        assert not TOKEN_FIELDS & set(response.data)
        _assert_no_tokens(response)

    def test_member_role_update_response_omits_token(self, member_client, workspace, member_invite):
        response = member_client.patch(_detail_url(workspace.slug, member_invite.id), {"role": 5}, format="json")

        assert response.status_code == status.HTTP_200_OK
        assert response.data["role"] == 5
        _assert_no_tokens(response)

    def test_member_cannot_join_with_listed_admin_invitation(self, member_client, workspace, admin_invite):
        listed = next(row for row in member_client.get(_list_url(workspace.slug)).data if row["role"] == 20)
        account = UserFactory(email=listed["email"])

        response = _client(account).post(
            reverse("workspace-join", kwargs={"slug": workspace.slug, "pk": listed["id"]}),
            {"accepted": True, "token": listed.get("token", "")},
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert not WorkspaceMember.objects.filter(workspace=workspace, member=account).exists()
        assert WorkspaceMemberInvite.objects.filter(pk=admin_invite.pk).exists()

    def test_member_cannot_update_invitation_above_own_role(self, member_client, workspace, admin_invite):
        response = member_client.patch(_detail_url(workspace.slug, admin_invite.id), {"role": 15}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        admin_invite.refresh_from_db()
        assert admin_invite.role == 20

    def test_member_cannot_delete_invitation_above_own_role(self, member_client, workspace, admin_invite):
        response = member_client.delete(_detail_url(workspace.slug, admin_invite.id))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert WorkspaceMemberInvite.objects.filter(pk=admin_invite.pk).exists()

    def test_member_can_delete_invitation_within_own_role(self, member_client, workspace, member_invite):
        response = member_client.delete(_detail_url(workspace.slug, member_invite.id))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not WorkspaceMemberInvite.objects.filter(pk=member_invite.pk).exists()

    def test_admin_list_includes_tokens(self, session_client, workspace):
        response = session_client.get(_list_url(workspace.slug))

        assert response.status_code == status.HTTP_200_OK
        tokens = {row["token"] for row in response.data}
        assert tokens == {ADMIN_INVITE_TOKEN, MEMBER_INVITE_TOKEN}
        for row in response.data:
            assert row["token"] in row["invite_link"]

    def test_admin_can_delete_admin_invitation(self, session_client, workspace, admin_invite):
        response = session_client.delete(_detail_url(workspace.slug, admin_invite.id))

        assert response.status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.parametrize(
        "role, expected, stored_roles", [(15, status.HTTP_200_OK, [15]), (20, status.HTTP_400_BAD_REQUEST, [])]
    )
    def test_member_invites_up_to_own_role(self, member_client, workspace, role, expected, stored_roles):
        response = member_client.post(
            _list_url(workspace.slug), {"emails": [{"email": "another@plane.so", "role": role}]}, format="json"
        )

        assert response.status_code == expected
        invites = WorkspaceMemberInvite.objects.filter(workspace=workspace, email="another@plane.so")
        assert list(invites.values_list("role", flat=True)) == stored_roles

    def test_invitee_joins_with_emailed_token(self, workspace, admin_invite):
        invitee = UserFactory(email=admin_invite.email)

        response = _client(invitee).post(
            reverse("workspace-join", kwargs={"slug": workspace.slug, "pk": admin_invite.id}),
            {"accepted": True, "token": ADMIN_INVITE_TOKEN},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert WorkspaceMember.objects.get(workspace=workspace, member=invitee).role == 20
