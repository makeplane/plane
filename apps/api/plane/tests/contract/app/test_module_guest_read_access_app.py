# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Archived modules and module links follow the role rule of module detail.

Module detail answers project admins and members, and a workspace admin who is a member of the project at
any role. The archived module list and detail and a module's links answer the same people, and refuse a
project guest the same way.
"""

from types import SimpleNamespace

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import Module, ModuleLink, Project
from plane.tests.factories import ProjectFactory, ProjectMemberFactory, UserFactory, WorkspaceMemberFactory

ADMIN, MEMBER, GUEST = 20, 15, 5

ROUTES = ("archived module list", "archived module detail", "module link list", "module link detail")


@pytest.fixture
def setup(db, workspace):
    project = ProjectFactory(workspace=workspace)
    common = {"project": project, "workspace": workspace}
    module = Module.objects.create(name="Release", **common)
    archived_module = Module.objects.create(name="Beta", archived_at=timezone.now(), **common)
    link = ModuleLink.objects.create(module=module, url="https://example.com", **common)
    project_url = f"/api/workspaces/{workspace.slug}/projects/{project.id}"
    return SimpleNamespace(
        project=project,
        urls={
            "module detail": f"{project_url}/modules/{module.id}/",
            "archived module list": f"{project_url}/archived-modules/",
            "archived module detail": f"{project_url}/archived-modules/{archived_module.id}/",
            "module link list": f"{project_url}/modules/{module.id}/module-links/",
            "module link detail": f"{project_url}/modules/{module.id}/module-links/{link.id}/",
        },
    )


def client_for(project, workspace_role, project_role):
    user = UserFactory()
    WorkspaceMemberFactory(workspace=project.workspace, member=user, role=workspace_role)
    ProjectMemberFactory(project=project, member=user, role=project_role)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.contract
@pytest.mark.django_db
class TestModuleGuestReadAccess:
    @pytest.mark.parametrize("route", ROUTES)
    @pytest.mark.parametrize("guest_view_all_features", [False, True])
    def test_project_guest_is_refused_as_on_module_detail(self, setup, guest_view_all_features, route):
        Project.objects.filter(id=setup.project.id).update(guest_view_all_features=guest_view_all_features)
        client = client_for(setup.project, GUEST, GUEST)
        refusal = client.get(setup.urls["module detail"])
        assert refusal.status_code == 403

        response = client.get(setup.urls[route])

        assert (response.status_code, response.data) == (403, refusal.data)

    @pytest.mark.parametrize("route", ROUTES)
    @pytest.mark.parametrize("workspace_role, project_role", [(ADMIN, ADMIN), (MEMBER, MEMBER), (ADMIN, GUEST)])
    def test_everyone_module_detail_answers_can_read(self, setup, workspace_role, project_role, route):
        client = client_for(setup.project, workspace_role, project_role)
        assert client.get(setup.urls["module detail"]).status_code == 200

        assert client.get(setup.urls[route]).status_code == 200
