# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The project switch that turns the Mindmap on and off, set on the Feature Settings page."""

# Third party imports
import pytest
from rest_framework import status

# Module imports
from plane.db.models import Project, ProjectMember

PROJECTS_URL = "/api/workspaces/{slug}/projects/"


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Mind", identifier="MND", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


def _listed(client, workspace, project):
    response = client.get(PROJECTS_URL.format(slug=workspace.slug))
    assert response.status_code == status.HTTP_200_OK
    return next(row for row in response.json() if row["id"] == str(project.id))


@pytest.mark.contract
@pytest.mark.django_db
def test_a_project_starts_with_the_mindmap_on(session_client, workspace, project):
    assert _listed(session_client, workspace, project)["mindmap_view"] is True


@pytest.mark.contract
@pytest.mark.django_db
def test_an_admin_turns_the_mindmap_off_and_on(session_client, workspace, project):
    url = f"{PROJECTS_URL.format(slug=workspace.slug)}{project.id}/"

    off = session_client.patch(url, {"mindmap_view": False}, format="json")
    assert off.status_code == status.HTTP_200_OK
    project.refresh_from_db()
    assert project.mindmap_view is False
    assert _listed(session_client, workspace, project)["mindmap_view"] is False

    on = session_client.patch(url, {"mindmap_view": True}, format="json")
    assert on.status_code == status.HTTP_200_OK
    project.refresh_from_db()
    assert project.mindmap_view is True
