# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A v1 cycle's owner must be an active member of its project.

Before the fix, ``owned_by`` took any user id, and ``?expand=owned_by`` then returned that user's
email, name and avatar: any API caller could look up any user on the instance.
"""

from uuid import uuid4

import pytest
from rest_framework import status

from plane.db.models import Cycle, Project, ProjectMember, User


def make_user():
    unique = uuid4().hex[:8]
    return User.objects.create(email=f"user-{unique}@plane.so", username=f"user_{unique}")


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Owner", identifier="OWN", workspace=workspace, cycle_view=True)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def cycle(project, create_user):
    return Cycle.objects.create(name="Sprint", project=project, workspace=project.workspace, owned_by=create_user)


def cycles_url(project):
    return f"/api/v1/workspaces/{project.workspace.slug}/projects/{project.id}/cycles/"


@pytest.mark.contract
@pytest.mark.django_db
class TestCycleOwnerScope:
    def test_create_rejects_unrelated_owner(self, api_key_client, project):
        stranger = make_user()

        response = api_key_client.post(
            cycles_url(project) + "?expand=owned_by", {"name": "Spy", "owned_by": str(stranger.id)}, format="json"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert stranger.email not in str(response.data)
        assert not Cycle.objects.filter(name="Spy").exists()

    def test_update_rejects_unrelated_or_inactive_owner(self, api_key_client, project, cycle, create_user):
        former = make_user()
        ProjectMember.objects.create(project=project, member=former, workspace=project.workspace, is_active=False)
        url = f"{cycles_url(project)}{cycle.id}/?expand=owned_by"

        for user in (make_user(), former):
            response = api_key_client.patch(url, {"owned_by": str(user.id)}, format="json")
            assert response.status_code == status.HTTP_400_BAD_REQUEST
            assert user.email not in str(response.data)

        cycle.refresh_from_db()
        assert cycle.owned_by_id == create_user.id

    def test_update_accepts_project_member_owner(self, api_key_client, project, cycle, mock_celery):
        member = make_user()
        ProjectMember.objects.create(project=project, member=member, workspace=project.workspace, role=15)

        response = api_key_client.patch(
            f"{cycles_url(project)}{cycle.id}/", {"owned_by": str(member.id)}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK
        cycle.refresh_from_db()
        assert cycle.owned_by_id == member.id
