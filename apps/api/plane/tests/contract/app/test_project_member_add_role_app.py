# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Adding project members checks each entry's role as an integer, once per member.

The workspace-role ceiling compared the raw JSON role against integer lists, and bulk_create /
bulk_update skip validation, so a workspace guest sent with role "20" (a string) was stored as a
project admin. A repeated member_id was checked with its last role but created with its first, and
the endpoint could change the role of an existing member whose role equals the requester's.
"""

from unittest import mock
from uuid import UUID, uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Project, ProjectMember, User, WorkspaceMember


@pytest.fixture(autouse=True)
def _no_email():
    with mock.patch("plane.app.views.project.member.project_add_user_email"):
        yield


def make_user(workspace, ws_role):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"user-{unique}@plane.so", username=f"user_{unique}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=ws_role)
    return user


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Members", identifier="MEM", workspace=workspace)
    # create_user is the workspace admin and a project admin
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def admin_client(workspace, project):
    """A project admin who is only a member of the workspace, so no workspace-admin bypass applies."""
    user = make_user(workspace, ws_role=15)
    ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=20)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def add(client, project, members):
    url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/members/"
    return client.post(url, {"members": members}, format="json")


@pytest.mark.contract
@pytest.mark.django_db
class TestProjectMemberAddRole:
    @pytest.mark.parametrize("role", [20, "20", 20.0, True, 7])
    def test_workspace_guest_cannot_be_added_as_admin(self, admin_client, workspace, project, role):
        guest = make_user(workspace, ws_role=5)

        response = add(admin_client, project, [{"member_id": str(guest.id), "role": role}])

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not ProjectMember.objects.filter(project=project, member=guest).exists()

    def test_numeric_member_id_checks_and_adds_the_same_user(self, admin_client, workspace, project):
        # A JSON number whose digits also read as a UUID: Django would store uuid.UUID(int=number)
        number = 11111111111141118111111111111111
        checked = User.objects.create(id=UUID(str(number)), email="checked@plane.so", username="checked")
        WorkspaceMember.objects.create(workspace=workspace, member=checked, role=20)
        other = User.objects.create(id=UUID(int=number), email="other@plane.so", username="other")
        WorkspaceMember.objects.create(workspace=workspace, member=other, role=5)

        response = add(admin_client, project, [{"member_id": number, "role": 20}])

        assert response.status_code in (status.HTTP_200_OK, status.HTTP_201_CREATED), response.data
        assert ProjectMember.objects.get(project=project, member=checked).role == 20
        assert not ProjectMember.objects.filter(project=project, member=other).exists()

    def test_repeated_member_is_refused(self, admin_client, workspace, project):
        guest = make_user(workspace, ws_role=5)

        response = add(
            admin_client, project, [{"member_id": str(guest.id), "role": 20}, {"member_id": str(guest.id), "role": 5}]
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not ProjectMember.objects.filter(project=project, member=guest).exists()

    def test_cannot_demote_a_member_with_an_equal_role(self, admin_client, workspace, project):
        peer = make_user(workspace, ws_role=15)
        ProjectMember.objects.create(project=project, member=peer, workspace=workspace, role=20)

        response = add(admin_client, project, [{"member_id": str(peer.id), "role": 5}])

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert ProjectMember.objects.get(project=project, member=peer).role == 20

    def test_adds_members_with_valid_roles(self, admin_client, workspace, project):
        guest = make_user(workspace, ws_role=5)
        member = make_user(workspace, ws_role=15)

        response = add(
            admin_client,
            project,
            [{"member_id": str(guest.id), "role": 5}, {"member_id": str(member.id)}],
        )

        assert response.status_code in (status.HTTP_200_OK, status.HTTP_201_CREATED), response.data
        roles = dict(ProjectMember.objects.filter(project=project).values_list("member_id", "role"))
        assert roles[guest.id] == 5
        assert roles[member.id] == 5  # role defaults to guest
