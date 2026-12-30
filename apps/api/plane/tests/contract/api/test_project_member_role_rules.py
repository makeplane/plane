# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The v1 project member routes follow the web app's role rules.

The change and remove cases run against the web app route and the v1 route and expect the same
answer from both:

* PATCH: a project admin cannot change a member whose role is equal to or higher than their own,
  cannot give a role equal to or higher than their own, and cannot change their own membership.
  A workspace admin who is in the project is not limited by their project role.
* DELETE: nobody removes their own membership or a member with a higher role, workspace admins
  included. A member with an equal role can be removed.

On v1, PATCH also leaves the membership with its user, project and workspace, and POST accepts
only the three roles as given and never changes the role of someone who is already a member.
"""

from uuid import uuid4

import pytest
from django.db import transaction
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import APIToken, Project, ProjectMember, User, Workspace, WorkspaceMember

ADMIN, MEMBER, GUEST = 20, 15, 5


def add_member(project, ws_role, project_role=None):
    """A new workspace member, as a ProjectMember when project_role is given, else as a User."""
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"user-{unique}@plane.so", username=f"user_{unique}")
    WorkspaceMember.objects.create(workspace=project.workspace, member=user, role=ws_role)
    if project_role is None:
        return user
    return ProjectMember.objects.create(project=project, member=user, workspace=project.workspace, role=project_role)


def members_url(project, route="v1"):
    prefix = "/api/v1" if route == "v1" else "/api"
    return f"{prefix}/workspaces/{project.workspace.slug}/projects/{project.id}/members/"


def client_for(user, route="v1"):
    """An API key client for the v1 route, a signed-in client for the web app route."""
    client = APIClient()
    if route == "v1":
        client.credentials(HTTP_X_API_KEY=APIToken.objects.create(user=user, label="key").token)
    else:
        client.force_authenticate(user=user)
    return client


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Role Rules", identifier="ROLES", workspace=workspace)
    # create_user is the workspace admin and a project admin
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=ADMIN)
    return project


@pytest.fixture
def project_admin(project):
    """A project admin who is only a member of the workspace, so no workspace-admin bypass applies."""
    return add_member(project, MEMBER, ADMIN)


@pytest.fixture(params=["app", "v1"])
def send(request, project):
    """send(user, method, membership, body): the same request on the web app route or the v1 route."""

    def _send(user, method, membership, data=None):
        url = f"{members_url(project, request.param)}{membership.id}/"
        return getattr(client_for(user, request.param), method)(url, data, format="json")

    return _send


@pytest.mark.contract
@pytest.mark.django_db
class TestChangeProjectMemberRole:
    def test_cannot_change_a_member_with_an_equal_role(self, send, project, project_admin):
        peer = add_member(project, MEMBER, ADMIN)

        response = send(project_admin.member, "patch", peer, {"role": MEMBER})

        assert response.status_code == status.HTTP_403_FORBIDDEN
        peer.refresh_from_db()
        assert peer.role == ADMIN

    def test_cannot_give_a_role_equal_to_their_own(self, send, project, project_admin):
        member = add_member(project, MEMBER, MEMBER)

        response = send(project_admin.member, "patch", member, {"role": ADMIN})

        assert response.status_code == status.HTTP_403_FORBIDDEN
        member.refresh_from_db()
        assert member.role == MEMBER

    @pytest.mark.parametrize("body", [{"role": MEMBER}, {}])
    def test_cannot_change_their_own_membership(self, send, project_admin, body):
        response = send(project_admin.member, "patch", project_admin, body)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        project_admin.refresh_from_db()
        assert project_admin.role == ADMIN

    @pytest.mark.parametrize("current, new", [(MEMBER, GUEST), (GUEST, MEMBER)])
    def test_can_change_roles_below_their_own(self, send, project, project_admin, current, new):
        member = add_member(project, MEMBER, current)

        response = send(project_admin.member, "patch", member, {"role": new})

        assert response.status_code == status.HTTP_200_OK
        member.refresh_from_db()
        assert member.role == new

    def test_workspace_admin_is_not_limited_by_their_project_role(self, send, project, create_user):
        workspace_admin = add_member(project, ADMIN, GUEST)
        admin = ProjectMember.objects.get(project=project, member=create_user)

        response = send(workspace_admin.member, "patch", admin, {"role": MEMBER})
        assert response.status_code == status.HTTP_200_OK
        admin.refresh_from_db()
        assert admin.role == MEMBER

        response = send(workspace_admin.member, "patch", workspace_admin, {"role": ADMIN})
        assert response.status_code == status.HTTP_200_OK
        workspace_admin.refresh_from_db()
        assert workspace_admin.role == ADMIN


@pytest.mark.contract
@pytest.mark.django_db
class TestRemoveProjectMember:
    def test_cannot_remove_their_own_membership(self, send, project_admin):
        response = send(project_admin.member, "delete", project_admin)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        project_admin.refresh_from_db()
        assert project_admin.is_active is True

    def test_cannot_remove_a_member_with_a_higher_role(self, send, project, project_admin):
        # A workspace admin may use the route as a project member, but removes by project role
        workspace_admin = add_member(project, ADMIN, MEMBER)

        response = send(workspace_admin.member, "delete", project_admin)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        project_admin.refresh_from_db()
        assert project_admin.is_active is True

    @pytest.mark.parametrize("role", [ADMIN, MEMBER, GUEST])
    def test_can_remove_a_member_with_an_equal_or_lower_role(self, send, project, project_admin, role):
        member = add_member(project, MEMBER, role)

        response = send(project_admin.member, "delete", member)

        assert response.status_code == status.HTTP_204_NO_CONTENT
        member.refresh_from_db()
        assert member.is_active is False


@pytest.mark.contract
@pytest.mark.django_db
class TestProjectMemberStaysWithItsUserAndProject:
    def test_patch_cannot_move_a_membership_to_another_user(self, api_key_client, project):
        membership = add_member(project, MEMBER, MEMBER)
        holder_id = membership.member_id
        other = add_member(project, MEMBER)

        response = api_key_client.patch(
            f"{members_url(project)}{membership.id}/", {"member": str(other.id)}, format="json"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        membership.refresh_from_db()
        assert membership.member_id == holder_id

    def test_patch_accepts_the_current_member(self, api_key_client, project):
        membership = add_member(project, MEMBER, MEMBER)

        response = api_key_client.patch(
            f"{members_url(project)}{membership.id}/",
            {"member": str(membership.member_id), "role": GUEST},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert set(response.data) == {"id", "member", "role"}
        membership.refresh_from_db()
        assert membership.role == GUEST

    def test_patch_ignores_project_and_workspace(self, api_key_client, project, create_user):
        membership = add_member(project, MEMBER, MEMBER)
        other_workspace = Workspace.objects.create(name="Other", slug="other-workspace", owner=create_user)
        other_project = Project.objects.create(name="Other", identifier="OTHER", workspace=project.workspace)

        response = api_key_client.patch(
            f"{members_url(project)}{membership.id}/",
            {"project": str(other_project.id), "workspace": str(other_workspace.id), "role": GUEST},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        membership.refresh_from_db()
        assert membership.project_id == project.id
        assert membership.workspace_id == project.workspace_id
        assert membership.role == GUEST


@pytest.mark.contract
@pytest.mark.django_db
class TestAddProjectMemberRoleValues:
    @pytest.mark.parametrize("role", [20, "20", 20.0, True, 7])
    def test_workspace_guest_cannot_be_added_as_admin(self, project, project_admin, role):
        guest = add_member(project, GUEST)

        response = client_for(project_admin.member).post(
            members_url(project), {"member": str(guest.id), "role": role}, format="json"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not ProjectMember.objects.filter(project=project, member=guest).exists()

    def test_cannot_change_the_role_of_an_existing_member(self, project, project_admin):
        peer = add_member(project, MEMBER, ADMIN)

        # The refused insert would otherwise leave the test's transaction unusable
        with transaction.atomic():
            response = client_for(project_admin.member).post(
                members_url(project), {"member": str(peer.member_id), "role": GUEST}, format="json"
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        peer.refresh_from_db()
        assert peer.role == ADMIN
