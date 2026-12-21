# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for looking up a published project's anchor by project id.

Space's public project link (``/<workspace>/<project>``) calls
``/api/public/workspaces/<slug>/projects/<project_id>/anchor/`` without a session
to find the published board. It answers only for a project with a published
board in that workspace, and 404s otherwise.
"""

from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import DeployBoard, Project, User, Workspace


def _anchor_url(slug, project_id):
    return f"/api/public/workspaces/{slug}/projects/{project_id}/anchor/"


def _publish(workspace, project):
    return DeployBoard.objects.create(
        workspace=workspace, project=project, entity_name="project", entity_identifier=project.id
    )


@pytest.fixture
def project(db, workspace):
    return Project.objects.create(name="Published", identifier="PUB", workspace=workspace)


@pytest.fixture
def board(db, workspace, project):
    return _publish(workspace, project)


@pytest.mark.contract
@pytest.mark.django_db
class TestProjectAnchorLookup:
    def test_anonymous_gets_published_board_anchor(self, workspace, project, board):
        response = APIClient().get(_anchor_url(workspace.slug, project.id))

        assert response.status_code == status.HTTP_200_OK
        assert response.data["anchor"] == board.anchor

    def test_unpublished_project_is_not_found(self, workspace, project, board):
        client = APIClient()
        unpublished = Project.objects.create(name="Unpublished", identifier="UNP", workspace=workspace)

        assert client.get(_anchor_url(workspace.slug, unpublished.id)).status_code == status.HTTP_404_NOT_FOUND
        assert client.get(_anchor_url(workspace.slug, uuid4())).status_code == status.HTTP_404_NOT_FOUND

        board.delete()
        assert client.get(_anchor_url(workspace.slug, project.id)).status_code == status.HTTP_404_NOT_FOUND

    def test_project_from_another_workspace_is_not_found(self, workspace, board):
        unique = uuid4().hex[:8]
        owner = User.objects.create(email=f"other-{unique}@plane.so", username=f"other_{unique}")
        other_workspace = Workspace.objects.create(name="Other", slug=f"other-{unique}", owner=owner)
        other_project = Project.objects.create(name="Other", identifier="OTH", workspace=other_workspace)
        other_board = _publish(other_workspace, other_project)
        client = APIClient()

        own_slug_response = client.get(_anchor_url(other_workspace.slug, other_project.id))
        assert own_slug_response.status_code == status.HTTP_200_OK
        assert own_slug_response.data["anchor"] == other_board.anchor
        assert client.get(_anchor_url(workspace.slug, other_project.id)).status_code == status.HTTP_404_NOT_FOUND
