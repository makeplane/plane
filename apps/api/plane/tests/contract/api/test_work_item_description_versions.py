# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Description changes made through the public API appear in a work item's version history.

The app's work item views queue issue_description_version_task on create and update; the
public API views did not, so a description written through the API (or the MCP server,
which uses it) never got a version and was lost from the history once overwritten.
"""

from unittest.mock import patch

import pytest
from rest_framework import status

from plane.bgtasks.issue_description_version_task import issue_description_version_task
from plane.db.models import Issue, IssueDescriptionVersion, Project, ProjectMember


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Versions", identifier="VER", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def run_version_task(mock_celery):
    """Run the description version task inline; every other task stays mocked."""
    with patch.object(
        issue_description_version_task, "delay", side_effect=lambda **kwargs: issue_description_version_task(**kwargs)
    ):
        yield


def _versions(issue_id):
    return list(
        IssueDescriptionVersion.objects.filter(issue_id=issue_id)
        .order_by("last_saved_at")
        .values_list("description_html", flat=True)
    )


def _url(workspace, project, pk=None):
    base = f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/work-items/"
    return f"{base}{pk}/" if pk else base


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.usefixtures("run_version_task")
class TestWorkItemDescriptionVersions:
    def test_create_records_a_version(self, api_key_client, workspace, project):
        response = api_key_client.post(
            _url(workspace, project), {"name": "Item", "description_html": "<p>first</p>"}, format="json"
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert _versions(response.data["id"]) == ["<p>first</p>"]

    def test_patch_records_the_new_description(self, api_key_client, workspace, project, create_user):
        issue = Issue.objects.create(
            name="Item", description_html="<p>old</p>", project=project, workspace=workspace, created_by=create_user
        )

        response = api_key_client.patch(
            _url(workspace, project, issue.id), {"description_html": "<p>new</p>"}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK
        assert _versions(issue.id) == ["<p>new</p>"]

    def test_patch_without_a_description_change_records_nothing(self, api_key_client, workspace, project, create_user):
        issue = Issue.objects.create(
            name="Item", description_html="<p>same</p>", project=project, workspace=workspace, created_by=create_user
        )

        response = api_key_client.patch(_url(workspace, project, issue.id), {"name": "Renamed"}, format="json")

        assert response.status_code == status.HTTP_200_OK
        assert _versions(issue.id) == []
