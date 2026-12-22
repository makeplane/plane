# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""PATCH /api/v1/workspaces/<slug>/projects/<id>/ accepts only the project's own state as ``default_state``."""

import pytest
from rest_framework import status

from plane.db.models import Project, State
from plane.tests.factories import ProjectFactory, ProjectMemberFactory


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.fixture
def project(workspace, create_user):
    project = ProjectFactory(workspace=workspace, identifier="MINE")
    ProjectMemberFactory(project=project, member=create_user, role=20)
    return project


@pytest.fixture
def own_state(project):
    return State.objects.create(name="Cancelled", group="cancelled", project=project)


@pytest.fixture
def patch_default_state(api_key_client, workspace, project):
    def patch(value):
        response = api_key_client.patch(
            f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/", {"default_state": value}, format="json"
        )
        project.refresh_from_db()
        return response

    return patch


@pytest.mark.contract
@pytest.mark.django_db
class TestProjectV1DefaultState:
    def test_update_accepts_own_state(self, patch_default_state, project, own_state):
        response = patch_default_state(str(own_state.id))

        assert response.status_code == status.HTTP_200_OK, response.data
        assert project.default_state_id == own_state.id

    def test_update_rejects_another_projects_state(self, patch_default_state, workspace, project, own_state):
        Project.objects.filter(pk=project.pk).update(default_state=own_state)
        other_project = ProjectFactory(workspace=workspace, identifier="OTHER")
        other_state = State.objects.create(name="Cancelled", group="cancelled", project=other_project)

        response = patch_default_state(str(other_state.id))

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "default_state" in response.data
        assert project.default_state_id == own_state.id

    def test_update_accepts_null(self, patch_default_state, project, own_state):
        Project.objects.filter(pk=project.pk).update(default_state=own_state)

        response = patch_default_state(None)

        assert response.status_code == status.HTTP_200_OK, response.data
        assert project.default_state_id is None
