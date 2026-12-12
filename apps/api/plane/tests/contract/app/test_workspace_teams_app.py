# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import uuid

import pytest
from django.urls import reverse
from rest_framework import status

from plane.app.views.workspace import teams as teams_views
from plane.db.models import Team, TeamMember, User, Workspace, WorkspaceMember, WorkspaceRole

ADMIN = 20
MEMBER = 15


@pytest.fixture
def plain_member(db, workspace):
    user = User.objects.create(email="teams-member@plane.so", username="teams_member", first_name="Member")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=MEMBER)
    return user


@pytest.fixture
def outsider(db):
    return User.objects.create(email="teams-outsider@plane.so", username="teams_outsider")


@pytest.fixture
def lead_role(db, workspace):
    return WorkspaceRole.objects.create(workspace=workspace, title="Lead", description="Leads the team")


def _roles_url(slug):
    return reverse("workspace-roles", kwargs={"slug": slug})


def _teams_url(slug):
    return reverse("workspace-teams", kwargs={"slug": slug})


def _members_url(slug, team_id):
    return reverse("workspace-team-members", kwargs={"slug": slug, "team_id": team_id})


@pytest.mark.contract
@pytest.mark.django_db
class TestWorkspaceRoles:
    def test_admin_creates_lists_updates_and_deletes_a_role(self, session_client, workspace):
        created = session_client.post(
            _roles_url(workspace.slug),
            {"title": "  Reviewer  ", "description": "Checks the work before release"},
            format="json",
        )
        assert created.status_code == status.HTTP_201_CREATED
        assert created.data["title"] == "Reviewer"
        role_id = created.data["id"]

        listed = session_client.get(_roles_url(workspace.slug))
        assert listed.status_code == status.HTTP_200_OK
        assert [row["title"] for row in listed.data] == ["Reviewer"]

        detail = reverse("workspace-role-detail", kwargs={"slug": workspace.slug, "role_id": role_id})
        patched = session_client.patch(detail, {"description": "Approves changes"}, format="json")
        assert patched.status_code == status.HTTP_200_OK
        assert patched.data["description"] == "Approves changes"

        deleted = session_client.delete(detail)
        assert deleted.status_code == status.HTTP_204_NO_CONTENT
        assert WorkspaceRole.objects.filter(workspace=workspace).count() == 0

    def test_a_role_needs_a_title(self, session_client, workspace):
        response = session_client.post(_roles_url(workspace.slug), {"title": "   "}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_a_duplicate_title_is_refused(self, session_client, workspace):
        session_client.post(_roles_url(workspace.slug), {"title": "Lead"}, format="json")

        response = session_client.post(_roles_url(workspace.slug), {"title": "Lead"}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_a_member_can_read_roles_but_not_define_them(self, api_client, workspace, plain_member):
        api_client.force_authenticate(user=plain_member)

        assert api_client.get(_roles_url(workspace.slug)).status_code == status.HTTP_200_OK
        assert api_client.post(_roles_url(workspace.slug), {"title": "Nope"}, format="json").status_code == (
            status.HTTP_403_FORBIDDEN
        )

    def test_deleting_a_role_clears_it_from_members_but_keeps_them_in_the_team(
        self, session_client, workspace, plain_member, lead_role
    ):
        team = Team.objects.create(workspace=workspace, name="Ops")
        TeamMember.objects.create(team=team, member=plain_member, role=lead_role)

        detail = reverse("workspace-role-detail", kwargs={"slug": workspace.slug, "role_id": lead_role.id})
        assert session_client.delete(detail).status_code == status.HTTP_204_NO_CONTENT

        assert TeamMember.objects.get(team=team, member=plain_member).role is None


@pytest.mark.contract
@pytest.mark.django_db
class TestWorkspaceTeams:
    def test_admin_creates_a_team_with_each_members_role(self, session_client, workspace, plain_member, lead_role):
        response = session_client.post(
            _teams_url(workspace.slug),
            {
                "name": "Platform",
                "description": "Core services",
                "members": [{"member_id": str(plain_member.id), "role_id": str(lead_role.id)}],
            },
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["name"] == "Platform"
        assert response.data["members"] == [
            {"member_id": str(plain_member.id), "role_id": str(lead_role.id), "role_title": "Lead"}
        ]
        assert TeamMember.objects.filter(team_id=response.data["id"], role=lead_role).count() == 1

    def test_a_member_can_be_added_without_a_role(self, session_client, workspace, plain_member):
        response = session_client.post(
            _teams_url(workspace.slug),
            {"name": "Design", "members": [{"member_id": str(plain_member.id), "role_id": None}]},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["members"][0]["role_id"] is None
        assert response.data["members"][0]["role_title"] is None

    def test_a_team_cannot_hold_someone_outside_the_workspace(self, session_client, workspace, outsider):
        response = session_client.post(
            _teams_url(workspace.slug),
            {"name": "Ghosts", "members": [{"member_id": str(outsider.id), "role_id": None}]},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert Team.objects.filter(workspace=workspace).count() == 0

    def test_a_role_from_another_workspace_is_refused(self, session_client, workspace, plain_member, outsider):
        other = Workspace.objects.create(name="Other", owner=outsider, slug="other-workspace")
        foreign_role = WorkspaceRole.objects.create(workspace=other, title="Foreign")

        response = session_client.post(
            _teams_url(workspace.slug),
            {
                "name": "Borrowed",
                "members": [{"member_id": str(plain_member.id), "role_id": str(foreign_role.id)}],
            },
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert Team.objects.filter(workspace=workspace).count() == 0

    def test_the_same_member_cannot_be_listed_twice(self, session_client, workspace, plain_member):
        response = session_client.post(
            _teams_url(workspace.slug),
            {
                "name": "Twice",
                "members": [
                    {"member_id": str(plain_member.id), "role_id": None},
                    {"member_id": str(plain_member.id), "role_id": None},
                ],
            },
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_members_can_be_added_and_their_role_changed(self, session_client, workspace, plain_member, lead_role):
        team = Team.objects.create(workspace=workspace, name="Design")

        added = session_client.post(
            _members_url(workspace.slug, team.id),
            {"members": [{"member_id": str(plain_member.id), "role_id": None}]},
            format="json",
        )
        assert added.status_code == status.HTTP_200_OK
        assert added.data["members"][0]["role_id"] is None

        changed = session_client.post(
            _members_url(workspace.slug, team.id),
            {"members": [{"member_id": str(plain_member.id), "role_id": str(lead_role.id)}]},
            format="json",
        )
        assert changed.status_code == status.HTTP_200_OK
        assert changed.data["members"] == [
            {"member_id": str(plain_member.id), "role_id": str(lead_role.id), "role_title": "Lead"}
        ]
        assert TeamMember.objects.filter(team=team).count() == 1

    def test_a_member_can_be_removed_from_a_team(self, session_client, workspace, plain_member):
        team = Team.objects.create(workspace=workspace, name="Design")
        TeamMember.objects.create(team=team, member=plain_member)

        removed = session_client.delete(
            reverse(
                "workspace-team-member-detail",
                kwargs={"slug": workspace.slug, "team_id": team.id, "member_id": plain_member.id},
            )
        )
        assert removed.status_code == status.HTTP_200_OK
        assert removed.data["members"] == []

    def test_a_team_name_is_unique_in_the_workspace(self, session_client, workspace):
        Team.objects.create(workspace=workspace, name="Sales")

        response = session_client.post(_teams_url(workspace.slug), {"name": "Sales"}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_renaming_or_deleting_an_unknown_team_is_not_found(self, session_client, workspace):
        url = reverse("workspace-team-detail", kwargs={"slug": workspace.slug, "team_id": uuid.uuid4()})

        assert session_client.patch(url, {"name": "X"}, format="json").status_code == status.HTTP_404_NOT_FOUND
        assert session_client.delete(url).status_code == status.HTTP_404_NOT_FOUND

    def test_a_member_cannot_create_a_team(self, api_client, workspace, plain_member):
        api_client.force_authenticate(user=plain_member)

        response = api_client.post(_teams_url(workspace.slug), {"name": "Nope"}, format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.contract
@pytest.mark.django_db
class TestTeamsFlagGate:
    def test_every_teams_endpoint_is_refused_when_the_flag_refuses(self, session_client, workspace, monkeypatch):
        refusal = {"error": "not in plan", "code": "feature_not_in_plan"}
        monkeypatch.setattr(teams_views, "teams_rejection", lambda workspace: refusal)

        assert session_client.get(_roles_url(workspace.slug)).status_code == status.HTTP_403_FORBIDDEN
        assert session_client.get(_teams_url(workspace.slug)).status_code == status.HTTP_403_FORBIDDEN
        assert (
            session_client.post(_roles_url(workspace.slug), {"title": "x"}, format="json").status_code
            == status.HTTP_403_FORBIDDEN
        )
