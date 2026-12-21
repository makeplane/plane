# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""``skip_activity`` only suppresses activity for a description-only update."""

from unittest import mock

import pytest
from rest_framework import status

from plane.db.models import Issue, Project, ProjectMember


@pytest.fixture
def issue(db, workspace, create_user):
    project = Project.objects.create(name="P", identifier="SKA", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20, is_active=True)
    issue = Issue(name="I", workspace=workspace, project=project)
    issue.save(created_by_id=create_user.id)
    return issue


def _patch(session_client, workspace, issue, payload):
    with (
        mock.patch("plane.app.views.issue.base.issue_activity") as issue_activity,
        mock.patch("plane.app.views.issue.base.model_activity"),
        mock.patch("plane.app.views.issue.base.issue_description_version_task"),
    ):
        response = session_client.patch(
            f"/api/workspaces/{workspace.slug}/projects/{issue.project_id}/issues/{issue.id}/",
            payload,
            format="json",
        )
    assert response.status_code == status.HTTP_204_NO_CONTENT, response.data
    return issue_activity


@pytest.mark.contract
@pytest.mark.django_db
class TestSkipActivityScope:
    def test_description_only_update_can_skip_activity(self, session_client, workspace, issue):
        issue_activity = _patch(
            session_client, workspace, issue, {"description_html": "<p>migrated</p>", "skip_activity": True}
        )

        issue_activity.delay.assert_not_called()

    def test_skip_activity_is_ignored_when_other_fields_change(self, session_client, workspace, issue):
        issue_activity = _patch(
            session_client,
            workspace,
            issue,
            {"priority": "urgent", "description_html": "<p>x</p>", "skip_activity": True},
        )

        issue_activity.delay.assert_called_once()
        assert Issue.objects.get(pk=issue.id).priority == "urgent"
