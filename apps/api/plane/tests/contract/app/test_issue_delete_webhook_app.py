# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""In-app work item delete, bulk delete, and intake delete queue deleted webhooks."""

from collections import Counter
from unittest import mock

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import CycleIssue, Intake, IntakeIssue, Issue, Project, ProjectMember, State

pytestmark = pytest.mark.contract


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Webhook Project",
        identifier="WHA",
        workspace=workspace,
        created_by=create_user,
        intake_view=True,
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def state(db, workspace, project):
    return State.objects.create(name="Todo", project=project, workspace=workspace, group="backlog", default=True)


def _issue(workspace, project, state, create_user, name):
    issue = Issue(name=name, workspace=workspace, project=project, state=state)
    issue.save(created_by_id=create_user.id)
    return issue


def _deleted_event_ids(webhook_activity):
    return [
        str(call.kwargs["event_id"])
        for call in webhook_activity.delay.call_args_list
        if call.kwargs.get("verb") == "deleted" and call.kwargs.get("event") == "issue"
    ]


@pytest.mark.django_db
def test_app_delete_queues_issue_deleted_webhook(session_client, workspace, project, state, create_user):
    issue = _issue(workspace, project, state, create_user, "App issue")

    with (
        mock.patch("plane.app.views.issue.base.issue_activity"),
        mock.patch("plane.app.views.issue.base.webhook_activity") as webhook_activity,
    ):
        response = session_client.delete(f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/")

    assert response.status_code == status.HTTP_204_NO_CONTENT, response.data
    assert _deleted_event_ids(webhook_activity) == [str(issue.id)]


@pytest.mark.django_db
def test_bulk_delete_queues_issue_deleted_webhook_per_issue(session_client, workspace, project, state, create_user):
    first = _issue(workspace, project, state, create_user, "First")
    second = _issue(workspace, project, state, create_user, "Second")

    with mock.patch("plane.app.views.issue.base.webhook_activity") as webhook_activity:
        response = session_client.delete(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/bulk-delete-issues/",
            {"issue_ids": [str(first.id), str(second.id)]},
            format="json",
        )

    assert response.status_code == status.HTTP_200_OK, response.data
    assert Counter(_deleted_event_ids(webhook_activity)) == Counter([str(first.id), str(second.id)])


@pytest.mark.django_db
def test_bulk_delete_skips_webhook_for_issue_this_request_did_not_delete(
    session_client, workspace, project, state, create_user
):
    live = _issue(workspace, project, state, create_user, "Live")
    archived = _issue(workspace, project, state, create_user, "Archived")
    already_deleted = _issue(workspace, project, state, create_user, "Deleted")
    moved_to_triage = _issue(workspace, project, state, create_user, "Triage")
    triage_state = State.objects.create(name="Triage", project=project, workspace=workspace, group="triage")
    real_cycle_filter = CycleIssue.objects.filter

    def mutate_after_selection(*args, **kwargs):
        # Candidate IDs are captured before related cycle rows are removed.
        Issue.objects.filter(pk=archived.id).update(archived_at=timezone.now().date())
        Issue.all_objects.filter(pk=already_deleted.id).update(deleted_at=timezone.now())
        Issue.objects.filter(pk=moved_to_triage.id).update(state=triage_state)
        return real_cycle_filter(*args, **kwargs)

    with (
        mock.patch("plane.app.views.issue.base.webhook_activity") as webhook_activity,
        mock.patch(
            "plane.app.views.issue.base.CycleIssue.objects.filter",
            side_effect=mutate_after_selection,
        ),
    ):
        response = session_client.delete(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/bulk-delete-issues/",
            {
                "issue_ids": [
                    str(live.id),
                    str(archived.id),
                    str(already_deleted.id),
                    str(moved_to_triage.id),
                ]
            },
            format="json",
        )

    assert response.status_code == status.HTTP_200_OK, response.data
    assert response.data["message"] == "1 issues were deleted"
    assert _deleted_event_ids(webhook_activity) == [str(live.id)]
    assert Issue.all_objects.filter(pk=archived.id, deleted_at__isnull=True).exists()
    assert Issue.all_objects.filter(pk=moved_to_triage.id, deleted_at__isnull=True).exists()
    assert Issue.all_objects.filter(pk=already_deleted.id, deleted_at__isnull=False).exists()


@pytest.mark.django_db
def test_app_intake_delete_queues_issue_deleted_webhook(session_client, workspace, project, state, create_user):
    intake = Intake.objects.create(name="Intake", project=project, workspace=workspace, is_default=True)
    issue = Issue(name="Intake issue", workspace=workspace, project=project, state=state)
    issue.save(created_by_id=create_user.id)
    IntakeIssue.objects.create(
        intake=intake, issue=issue, project=project, workspace=workspace, status=-2, created_by=create_user
    )

    with mock.patch("plane.app.views.intake.base.webhook_activity") as webhook_activity:
        response = session_client.delete(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/intake-issues/{issue.id}/"
        )

    assert response.status_code == status.HTTP_204_NO_CONTENT, response.data
    assert _deleted_event_ids(webhook_activity) == [str(issue.id)]
