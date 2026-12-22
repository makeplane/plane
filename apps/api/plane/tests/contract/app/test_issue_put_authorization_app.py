# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""PUT on a work item is authorized the same way as PATCH.

The PUT handler is overridden to apply the title rule, so the guard counts it as implemented. It
must still refuse a signed-in user who has no role in the project.
"""

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Issue, Project, ProjectMember, User, WorkspaceMember


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Auth", identifier="AUT", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def issue(project):
    return Issue.objects.create(name="item", project=project, priority="none")


def _url(workspace, project, issue):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/"


@pytest.fixture
def outsider(db):
    return User.objects.create(email="outsider@plane.so", username="outsider-put")


@pytest.fixture
def outsider_client(outsider):
    client = APIClient()
    client.force_authenticate(user=outsider)
    return client


@pytest.mark.contract
@pytest.mark.django_db
def test_a_user_with_no_role_in_the_workspace_cannot_put_a_work_item(outsider_client, workspace, project, issue):
    response = outsider_client.put(
        _url(workspace, project, issue), {"name": "item", "priority": "urgent"}, format="json"
    )

    issue.refresh_from_db()
    assert response.status_code in (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND), response.data
    assert issue.priority == "none"


@pytest.mark.contract
@pytest.mark.django_db
def test_a_workspace_member_outside_the_project_cannot_put_a_work_item(
    outsider, outsider_client, workspace, project, issue
):
    WorkspaceMember.objects.create(workspace=workspace, member=outsider, role=15, is_active=True)

    response = outsider_client.put(
        _url(workspace, project, issue), {"name": "item", "priority": "urgent"}, format="json"
    )

    issue.refresh_from_db()
    assert response.status_code in (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND), response.data
    assert issue.priority == "none"
