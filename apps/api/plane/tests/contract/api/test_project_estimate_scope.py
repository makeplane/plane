# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""PATCH /api/v1/workspaces/<slug>/projects/<id>/ accepts only the project's own estimate as ``estimate``."""

import pytest
from rest_framework import status

from plane.db.models import Estimate, Project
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
def own_estimate(project):
    return Estimate.objects.create(name="Points", project=project)


@pytest.fixture
def patch_estimate(api_key_client, workspace, project):
    def patch(value):
        response = api_key_client.patch(
            f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/", {"estimate": value}, format="json"
        )
        project.refresh_from_db()
        return response

    return patch


@pytest.mark.contract
@pytest.mark.django_db
class TestProjectV1Estimate:
    def test_update_rejects_another_projects_estimate(self, patch_estimate, workspace, project, own_estimate):
        Project.objects.filter(pk=project.pk).update(estimate=own_estimate)
        other_project = ProjectFactory(workspace=workspace, identifier="OTHER")
        other_estimate = Estimate.objects.create(name="Points", project=other_project)

        response = patch_estimate(str(other_estimate.id))

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "estimate" in response.data
        assert project.estimate_id == own_estimate.id

    def test_update_accepts_own_estimate(self, patch_estimate, project, own_estimate):
        response = patch_estimate(str(own_estimate.id))

        assert response.status_code == status.HTTP_200_OK, response.data
        assert project.estimate_id == own_estimate.id

    def test_update_accepts_null(self, patch_estimate, project, own_estimate):
        Project.objects.filter(pk=project.pk).update(estimate=own_estimate)

        response = patch_estimate(None)

        assert response.status_code == status.HTTP_200_OK, response.data
        assert project.estimate_id is None
