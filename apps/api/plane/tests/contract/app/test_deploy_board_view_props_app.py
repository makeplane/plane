# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for the layouts a project is published with.

The publish dialog sends the chosen layouts as ``view_props``, the name the
board is read and updated with, so the first publish has to read that name too.
"""

import pytest
from rest_framework import status

from plane.db.models import DeployBoard, Project, ProjectMember

# The layouts a published board can show
DEFAULT_LAYOUTS = {"list": True, "kanban": True}


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Board Project", identifier="BP", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.mark.contract
@pytest.mark.django_db
class TestDeployBoardViewProps:
    @pytest.mark.parametrize(
        "payload, expected",
        [
            ({"view_props": {"list": True, "kanban": False}}, {"list": True, "kanban": False}),
            ({}, DEFAULT_LAYOUTS),
        ],
        ids=["chosen-layouts", "no-choice"],
    )
    def test_first_publish_saves_the_layouts(self, session_client, workspace, project, payload, expected):
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/project-deploy-boards/", payload, format="json"
        )

        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["view_props"] == expected
        assert DeployBoard.objects.get(project=project).view_props == expected
