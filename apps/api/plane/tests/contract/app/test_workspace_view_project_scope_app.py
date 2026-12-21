# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The workspace views route only edits and deletes workspace-level views.

PATCH and DELETE /workspaces/<slug>/views/<pk>/ also reached project views, skipping the
active-project-membership check the project route enforces, so a member removed from a project
could still rename or delete a shared view they had created there.
"""

import pytest
from rest_framework import status

from plane.db.models import IssueView, Project, ProjectMember


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.fixture
def project_view(db, workspace, create_user):
    project = Project.objects.create(name="P", identifier="P", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=15, is_active=False)
    view = IssueView.objects.create(
        name="Shared", workspace=workspace, project=project, owned_by=create_user, query={}, access=1
    )
    IssueView.objects.filter(id=view.id).update(created_by=create_user)
    return view


def url(workspace, view):
    return f"/api/workspaces/{workspace.slug}/views/{view.id}/"


@pytest.mark.contract
class TestWorkspaceViewProjectScope:
    def test_removed_member_cannot_rename_project_view(self, session_client, workspace, project_view):
        response = session_client.patch(url(workspace, project_view), {"name": "Hijacked"}, format="json")

        assert response.status_code == status.HTTP_404_NOT_FOUND
        project_view.refresh_from_db()
        assert project_view.name == "Shared"

    def test_removed_member_cannot_delete_project_view(self, session_client, workspace, project_view):
        response = session_client.delete(url(workspace, project_view))

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert IssueView.objects.filter(id=project_view.id).exists()

    def test_workspace_view_still_editable_and_deletable(self, session_client, workspace, create_user):
        view = IssueView.objects.create(name="Mine", workspace=workspace, owned_by=create_user, query={}, access=1)
        IssueView.objects.filter(id=view.id).update(created_by=create_user)

        assert session_client.patch(url(workspace, view), {"name": "Renamed"}, format="json").status_code == 200
        delete_response = session_client.delete(url(workspace, view))
        assert delete_response.status_code == status.HTTP_204_NO_CONTENT
