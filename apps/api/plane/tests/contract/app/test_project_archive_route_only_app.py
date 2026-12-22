# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A project is archived and restored through its archive route only."""

from unittest import mock

import pytest
from rest_framework import status

from plane.db.models import Project, ProjectMember


@pytest.fixture(autouse=True)
def model_activity():
    with mock.patch("plane.app.views.project.base.model_activity") as model_activity:
        yield model_activity


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Before", identifier="ARC", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.mark.contract
@pytest.mark.django_db
class TestProjectArchiveRouteOnly:
    def test_update_ignores_archived_at(self, session_client, workspace, project, model_activity):
        response = session_client.patch(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/",
            {"name": "After", "inbox_view": True, "archived_at": "2026-01-01"},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["archived_at"] is None
        project.refresh_from_db()
        assert project.name == "After"
        assert project.archived_at is None
        # The ignored field is not reported as a change; the others still are
        assert model_activity.delay.call_args.kwargs["requested_data"] == {"name": "After", "inbox_view": True}

    def test_create_ignores_archived_at(self, session_client, workspace):
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/projects/",
            {"name": "New", "identifier": "NEW", "archived_at": "2026-01-01"},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert Project.objects.get(pk=response.data["id"]).archived_at is None

    def test_archive_route_archives_and_restores(self, session_client, workspace, project):
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/archive/"

        response = session_client.post(url)
        assert response.status_code == status.HTTP_200_OK
        project.refresh_from_db()
        assert project.archived_at is not None

        response = session_client.delete(url)
        assert response.status_code == status.HTTP_204_NO_CONTENT
        project.refresh_from_db()
        assert project.archived_at is None
