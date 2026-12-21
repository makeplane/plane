# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A project's ``default_state`` can only be one of its own states."""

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
def other_state(workspace):
    project = ProjectFactory(workspace=workspace, identifier="OTHER")
    return State.objects.create(name="Cancelled", group="cancelled", project=project)


def _projects_url(workspace):
    return f"/api/workspaces/{workspace.slug}/projects/"


@pytest.mark.contract
@pytest.mark.django_db
class TestProjectDefaultStateScope:
    def test_update_rejects_another_projects_state(self, session_client, workspace, project, own_state, other_state):
        Project.objects.filter(pk=project.pk).update(default_state=own_state)

        response = session_client.patch(
            f"{_projects_url(workspace)}{project.id}/", {"default_state": str(other_state.id)}, format="json"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "default_state" in response.data
        project.refresh_from_db()
        assert project.default_state_id == own_state.id

    def test_create_rejects_another_projects_state(self, session_client, workspace, other_state):
        response = session_client.post(
            _projects_url(workspace),
            {"name": "New", "identifier": "NEW", "default_state": str(other_state.id)},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "default_state" in response.data
        assert not Project.objects.filter(identifier="NEW").exists()

    def test_update_accepts_own_state_and_null(self, session_client, workspace, project, own_state):
        url = f"{_projects_url(workspace)}{project.id}/"
        for value in (own_state.id, None):
            response = session_client.patch(url, {"default_state": value and str(value)}, format="json")
            assert response.status_code == status.HTTP_200_OK
            project.refresh_from_db()
            assert project.default_state_id == value
