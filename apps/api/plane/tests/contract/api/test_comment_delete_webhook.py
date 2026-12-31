# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Public API comment delete queues an issue_comment deleted webhook."""

from unittest import mock

import pytest
from rest_framework import status

from plane.db.models import Issue, IssueComment, Project, ProjectMember, State

pytestmark = pytest.mark.contract


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Comment Webhook Project",
        identifier="CWH",
        workspace=workspace,
        created_by=create_user,
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def state(db, workspace, project):
    return State.objects.create(name="Todo", project=project, workspace=workspace, group="backlog", default=True)


@pytest.fixture
def issue(db, workspace, project, state, create_user):
    issue = Issue(name="Comment webhook issue", workspace=workspace, project=project, state=state)
    issue.save(created_by_id=create_user.id)
    return issue


@pytest.fixture
def comment(db, workspace, project, issue, create_user):
    return IssueComment.objects.create(
        issue=issue,
        project=project,
        workspace=workspace,
        actor=create_user,
        comment_html="<p>Delete me</p>",
    )


def _deleted_comment_webhook_calls(webhook_activity):
    return [
        call
        for call in webhook_activity.delay.call_args_list
        if call.kwargs.get("verb") == "deleted" and call.kwargs.get("event") == "issue_comment"
    ]


@pytest.mark.django_db
def test_api_comment_delete_queues_issue_comment_deleted_webhook(api_key_client, workspace, project, issue, comment):
    with (
        mock.patch("plane.api.views.issue.issue_activity"),
        mock.patch("plane.api.views.issue.webhook_activity") as webhook_activity,
    ):
        response = api_key_client.delete(
            f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/work-items/{issue.id}/comments/{comment.id}/"
        )

    assert response.status_code == status.HTTP_204_NO_CONTENT, response.data
    calls = _deleted_comment_webhook_calls(webhook_activity)
    assert len(calls) == 1
    assert str(calls[0].kwargs["event_id"]) == str(comment.id)
    assert not IssueComment.objects.filter(pk=comment.id).exists()
