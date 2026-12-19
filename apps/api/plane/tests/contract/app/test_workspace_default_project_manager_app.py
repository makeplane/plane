# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Inviting someone to a workspace as a future project manager: a Member there, Manager by default in projects."""

from unittest.mock import patch

import pytest
from rest_framework import status

from plane.billing.models import FeatureFlag
from plane.db.models import Project, ProjectMember, User, WorkspaceMember, WorkspaceMemberInvite

ADMIN, MANAGER, MEMBER, GUEST = 20, 18, 15, 5
INVITEE = "lead@plane.so"


@pytest.fixture(autouse=True)
def no_mail():
    with patch("plane.app.views.workspace.invite.workspace_invitation.delay"):
        yield


@pytest.fixture
def admin(api_client, create_user):
    api_client.force_authenticate(user=create_user)
    return api_client


@pytest.fixture
def manager_role_off(db):
    """The plan does not grant the manager role."""
    FeatureFlag.objects.update_or_create(
        code="project_manager_role", defaults={"name": "Project Manager role", "is_active": True}
    )


def _person(workspace, name, role=MEMBER, **fields):
    user = User.objects.create(email=f"{name}@plane.so", username=name, display_name=name)
    membership = WorkspaceMember.objects.create(workspace=workspace, member=user, role=role, **fields)
    return user, membership


def _invite(client, workspace, **entry):
    return client.post(
        f"/api/workspaces/{workspace.slug}/invitations/",
        {"emails": [{"email": INVITEE, "role": MEMBER, **entry}]},
        format="json",
    )


def _stored_invite(workspace):
    return WorkspaceMemberInvite.objects.get(workspace=workspace, email=INVITEE)


def _public_project(workspace):
    return Project.objects.create(name="Open", identifier="OP", workspace=workspace, network=2)


@pytest.mark.contract
class TestInviting:
    def test_an_admin_invites_a_future_manager(self, admin, workspace):
        response = _invite(admin, workspace, default_project_manager=True)

        assert response.status_code == status.HTTP_200_OK
        invite = _stored_invite(workspace)
        assert (invite.role, invite.default_project_manager) == (MEMBER, True)

    def test_an_ordinary_invite_is_not_a_manager(self, admin, workspace):
        _invite(admin, workspace)

        assert _stored_invite(workspace).default_project_manager is False

    @pytest.mark.parametrize("role", [GUEST, ADMIN])
    def test_only_a_member_can_be_a_future_manager(self, admin, workspace, role):
        response = _invite(admin, workspace, role=role, default_project_manager=True)

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_a_member_cannot_invite_a_future_manager(self, api_client, workspace):
        inviter, _ = _person(workspace, "inviter")
        api_client.force_authenticate(user=inviter)

        response = _invite(api_client, workspace, default_project_manager=True)

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_refused_when_the_plan_lacks_the_role(self, admin, workspace, manager_role_off):
        response = _invite(admin, workspace, default_project_manager=True)

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_changing_a_pending_invitation(self, admin, workspace):
        _invite(admin, workspace)
        url = f"/api/workspaces/{workspace.slug}/invitations/{_stored_invite(workspace).id}/"

        admin.patch(url, {"role": MEMBER, "default_project_manager": True}, format="json")
        assert _stored_invite(workspace).default_project_manager is True

        admin.patch(url, {"role": MEMBER}, format="json")
        assert _stored_invite(workspace).default_project_manager is False


@pytest.mark.contract
class TestAccepting:
    def test_joining_by_link_keeps_the_default(self, admin, api_client, workspace):
        _invite(admin, workspace, default_project_manager=True)
        invite = _stored_invite(workspace)
        invitee = User.objects.create(email=INVITEE, username="lead")
        api_client.force_authenticate(user=invitee)

        response = api_client.post(
            f"/api/workspaces/{workspace.slug}/invitations/{invite.id}/join/",
            {"token": invite.token, "accepted": True},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert WorkspaceMember.objects.get(workspace=workspace, member=invitee).default_project_manager is True

    @pytest.mark.parametrize("returning", [False, True])
    def test_accepting_from_the_list_keeps_the_default(self, admin, api_client, workspace, returning):
        _invite(admin, workspace, default_project_manager=True)
        invite = _stored_invite(workspace)
        invitee = User.objects.create(email=INVITEE, username="lead")
        if returning:
            WorkspaceMember.objects.create(workspace=workspace, member=invitee, role=GUEST, is_active=False)
        api_client.force_authenticate(user=invitee)

        api_client.post("/api/users/me/workspaces/invitations/", {"invitations": [str(invite.id)]}, format="json")

        membership = WorkspaceMember.objects.get(workspace=workspace, member=invitee)
        assert (membership.role, membership.default_project_manager) == (MEMBER, True)


@pytest.mark.contract
class TestMembers:
    def _url(self, workspace, membership):
        return f"/api/workspaces/{workspace.slug}/members/{membership.id}/"

    def test_the_list_says_who_is_a_default_manager(self, admin, workspace):
        _, membership = _person(workspace, "lead", default_project_manager=True)

        rows = admin.get(f"/api/workspaces/{workspace.slug}/members/").json()

        row = next(row for row in rows if row["id"] == str(membership.id))
        assert row["default_project_manager"] is True

    def test_an_admin_turns_it_on_and_off(self, admin, workspace):
        _, membership = _person(workspace, "lead")

        admin.patch(self._url(workspace, membership), {"role": MEMBER, "default_project_manager": True}, format="json")
        membership.refresh_from_db()
        assert membership.default_project_manager is True

        admin.patch(self._url(workspace, membership), {"role": GUEST}, format="json")
        membership.refresh_from_db()
        assert (membership.role, membership.default_project_manager) == (GUEST, False)

    def test_not_for_a_guest(self, admin, workspace):
        _, membership = _person(workspace, "lead")

        response = admin.patch(
            self._url(workspace, membership), {"role": GUEST, "default_project_manager": True}, format="json"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
class TestJoiningAProject:
    def _join(self, api_client, workspace, user, project):
        api_client.force_authenticate(user=user)
        api_client.post(
            f"/api/users/me/workspaces/{workspace.slug}/projects/invitations/",
            {"project_ids": [str(project.id)]},
            format="json",
        )
        return ProjectMember.objects.get(project=project, member=user).role

    def test_a_default_manager_joins_as_manager(self, api_client, workspace):
        user, _ = _person(workspace, "lead", default_project_manager=True)

        assert self._join(api_client, workspace, user, _public_project(workspace)) == MANAGER

    def test_an_ordinary_member_joins_as_member(self, api_client, workspace):
        user, _ = _person(workspace, "dev")

        assert self._join(api_client, workspace, user, _public_project(workspace)) == MEMBER

    def test_joins_as_member_when_the_plan_lacks_the_role(self, api_client, workspace, manager_role_off):
        user, _ = _person(workspace, "lead", default_project_manager=True)

        assert self._join(api_client, workspace, user, _public_project(workspace)) == MEMBER
