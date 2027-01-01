# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""External API module detail and archived lists follow the role rule of the app's module detail.

They answer project admins and members, and a workspace admin who is a member of the project at any role.
A project guest is refused.
"""

from types import SimpleNamespace

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import APIToken, Cycle, Module, Project
from plane.tests.factories import ProjectFactory, ProjectMemberFactory, UserFactory, WorkspaceMemberFactory

ADMIN, MEMBER, GUEST = 20, 15, 5

ROUTES = ("module detail", "archived modules", "archived cycles")


@pytest.fixture
def setup(db, workspace, create_user):
    project = ProjectFactory(workspace=workspace)
    common = {"project": project, "workspace": workspace}
    module = Module.objects.create(name="Release", **common)
    Module.objects.create(name="Beta", archived_at=timezone.now(), **common)
    Cycle.objects.create(name="Old sprint", owned_by=create_user, archived_at=timezone.now(), **common)
    project_url = f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}"
    return SimpleNamespace(
        project=project,
        urls={
            "module detail": f"{project_url}/modules/{module.id}/",
            "archived modules": f"{project_url}/archived-modules/",
            "archived cycles": f"{project_url}/archived-cycles/",
        },
    )


def client_for(project, workspace_role, project_role):
    user = UserFactory()
    WorkspaceMemberFactory(workspace=project.workspace, member=user, role=workspace_role)
    ProjectMemberFactory(project=project, member=user, role=project_role)
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=APIToken.objects.create(user=user, label="Test").token)
    return client


@pytest.mark.contract
@pytest.mark.django_db
class TestExternalApiModuleGuestReadAccess:
    @pytest.mark.parametrize("route", ROUTES)
    @pytest.mark.parametrize("guest_view_all_features", [False, True])
    def test_project_guest_is_refused(self, setup, guest_view_all_features, route):
        Project.objects.filter(id=setup.project.id).update(guest_view_all_features=guest_view_all_features)

        response = client_for(setup.project, GUEST, GUEST).get(setup.urls[route])

        assert (response.status_code, response.data) == (403, {"error": "You don't have the required permissions."})

    @pytest.mark.parametrize("route", ROUTES)
    @pytest.mark.parametrize("workspace_role, project_role", [(ADMIN, ADMIN), (MEMBER, MEMBER), (ADMIN, GUEST)])
    def test_admins_and_members_can_read(self, setup, workspace_role, project_role, route):
        response = client_for(setup.project, workspace_role, project_role).get(setup.urls[route])

        assert response.status_code == 200
