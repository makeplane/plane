# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The project list tells whether time tracking is on, so a work item can hide its timer row."""

# Third party imports
import pytest
from rest_framework import status

# Module imports
from plane.db.models import Project, ProjectMember


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("enabled", [True, False])
def test_the_project_list_carries_the_time_tracking_switch(session_client, workspace, create_user, enabled):
    project = Project.objects.create(
        name="Timed", identifier="TMD", workspace=workspace, is_time_tracking_enabled=enabled
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)

    response = session_client.get(f"/api/workspaces/{workspace.slug}/projects/")

    assert response.status_code == status.HTTP_200_OK
    [row] = [row for row in response.json() if row["id"] == str(project.id)]
    assert row["is_time_tracking_enabled"] is enabled
