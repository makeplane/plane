# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Public API work item delete queues a deleted webhook; PATCH must not."""

from unittest import mock

import pytest
from rest_framework import status

from plane.db.models import Intake, IntakeIssue, Issue, Project, ProjectMember, State

pytestmark = pytest.mark.contract


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Webhook Project",
        identifier="WH",
        workspace=workspace,
        created_by=create_user,
        intake_view=True,
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def state(db, workspace, project):
    return State.objects.create(name="Todo", project=project, workspace=workspace, group="backlog", default=True)


@pytest.fixture
def issue(db, workspace, project, state, create_user):
    issue = Issue(name="Webhook issue", workspace=workspace, project=project, state=state)
    issue.save(created_by_id=create_user.id)
    return issue


def _deleted_webhook_calls(webhook_activity):
    return [
        call
        for call in webhook_activity.delay.call_args_list
        if call.kwargs.get("verb") == "deleted" and call.kwargs.get("event") == "issue"
    ]


@pytest.mark.django_db
def test_api_delete_queues_issue_deleted_webhook(api_key_client, workspace, project, issue):
    with (
        mock.patch("plane.api.views.issue.issue_activity"),
        mock.patch("plane.api.views.issue.webhook_activity") as webhook_activity,
    ):
        response = api_key_client.delete(
            f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/work-items/{issue.id}/"
        )

    assert response.status_code == status.HTTP_204_NO_CONTENT, response.data
    calls = _deleted_webhook_calls(webhook_activity)
    assert len(calls) == 1
    assert str(calls[0].kwargs["event_id"]) == str(issue.id)


@pytest.mark.django_db
def test_api_patch_with_deleted_true_does_not_queue_deleted_webhook(api_key_client, workspace, project, issue):
    with (
        mock.patch("plane.api.views.issue.issue_activity"),
        mock.patch("plane.api.views.issue.model_activity"),
        mock.patch("plane.api.views.issue.webhook_activity") as webhook_activity,
    ):
        response = api_key_client.patch(
            f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/work-items/{issue.id}/",
            {"name": "Renamed", "deleted": True},
            format="json",
        )

    assert response.status_code == status.HTTP_200_OK, response.data
    issue.refresh_from_db()
    assert issue.name == "Renamed"
    assert Issue.objects.filter(pk=issue.id).exists()
    assert _deleted_webhook_calls(webhook_activity) == []


@pytest.mark.django_db
def test_api_intake_delete_queues_issue_deleted_webhook(api_key_client, workspace, project, state, create_user):
    intake = Intake.objects.create(name="Intake", project=project, workspace=workspace, is_default=True)
    issue = Issue(name="Intake issue", workspace=workspace, project=project, state=state)
    issue.save(created_by_id=create_user.id)
    IntakeIssue.objects.create(
        intake=intake, issue=issue, project=project, workspace=workspace, status=-2, created_by=create_user
    )

    with mock.patch("plane.api.views.intake.webhook_activity") as webhook_activity:
        response = api_key_client.delete(
            f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/intake-issues/{issue.id}/"
        )

    assert response.status_code == status.HTTP_204_NO_CONTENT, response.data
    calls = _deleted_webhook_calls(webhook_activity)
    assert len(calls) == 1
    assert str(calls[0].kwargs["event_id"]) == str(issue.id)
