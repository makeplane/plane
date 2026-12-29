# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A quick link belongs to the workspace in the URL; ``project`` in the request body is ignored."""

import pytest
from rest_framework import status

from plane.db.models import Project, WorkspaceUserLink


@pytest.fixture
def project(workspace):
    return Project.objects.create(name="Project", identifier="QL", workspace=workspace)


@pytest.mark.contract
@pytest.mark.django_db
class TestQuickLinkProject:
    def test_create_ignores_project(self, session_client, workspace, project):
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/quick-links/",
            {"title": "Docs", "url": "https://docs.example.com", "project": str(project.id)},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED, response.data
        link = WorkspaceUserLink.objects.get(pk=response.data["id"])
        assert link.project_id is None
        assert link.workspace_id == workspace.id

    def test_update_ignores_project(self, session_client, workspace, create_user, project):
        link = WorkspaceUserLink.objects.create(url="https://a.example.com", workspace=workspace, owner=create_user)

        response = session_client.patch(
            f"/api/workspaces/{workspace.slug}/quick-links/{link.id}/",
            {"title": "Renamed", "url": "https://b.example.com", "project": str(project.id)},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK, response.data
        link.refresh_from_db()
        assert link.title == "Renamed"
        assert link.project_id is None
        assert link.workspace_id == workspace.id
