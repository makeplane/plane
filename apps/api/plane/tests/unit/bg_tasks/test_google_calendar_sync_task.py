# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import date, timedelta
from unittest import mock

import pytest
from django.utils import timezone

from plane.bgtasks.google_calendar_sync_task import queue_issue_google_calendar_sync, sync_issue_to_google_calendar
from plane.db.models import GoogleCalendarEvent, GoogleCalendarToken, Issue, IssueAssignee, Project


@pytest.mark.unit
@pytest.mark.django_db
@pytest.mark.parametrize("issue_deleted", [False, True], ids=["unassigned", "deleted"])
def test_queue_sync_includes_mapped_user_after_assignee_removal(workspace, create_user, issue_deleted):
    project = Project.objects.create(name="Project", identifier="PRJ", workspace=workspace, created_by=create_user)
    issue = Issue.objects.create(name="Work item", project=project, workspace=workspace, target_date=date(2026, 1, 1))
    IssueAssignee.objects.create(issue=issue, assignee=create_user, project=project, workspace=workspace)
    GoogleCalendarToken.objects.create(
        user=create_user,
        access_token="access-token",
        refresh_token="refresh-token",
        token_expiry=timezone.now() + timedelta(days=1),
    )
    GoogleCalendarEvent.objects.create(user=create_user, issue=issue, google_event_id="google-event-id")

    deleted_at = timezone.now()
    if issue_deleted:
        issue.deleted_at = deleted_at
        issue.save(update_fields=["deleted_at"])
    IssueAssignee.objects.filter(issue=issue).update(deleted_at=deleted_at)

    with mock.patch.object(sync_issue_to_google_calendar, "delay") as sync_task:
        queue_issue_google_calendar_sync(issue.id)

    sync_task.assert_called_once_with(str(issue.id), str(create_user.id))


@pytest.mark.unit
@pytest.mark.django_db
def test_sync_deletes_calendar_event_after_assignee_removal(workspace, create_user):
    project = Project.objects.create(name="Project", identifier="PRJ", workspace=workspace, created_by=create_user)
    issue = Issue.objects.create(name="Work item", project=project, workspace=workspace, target_date=date(2026, 1, 1))
    IssueAssignee.objects.create(issue=issue, assignee=create_user, project=project, workspace=workspace)
    GoogleCalendarToken.objects.create(
        user=create_user,
        access_token="access-token",
        refresh_token="refresh-token",
        token_expiry=timezone.now() + timedelta(days=1),
    )
    GoogleCalendarEvent.objects.create(user=create_user, issue=issue, google_event_id="google-event-id")
    IssueAssignee.objects.filter(issue=issue).update(deleted_at=timezone.now())

    with (
        mock.patch("googleapiclient.discovery.build") as build_calendar,
        mock.patch("plane.bgtasks.google_calendar_sync_task._refresh_if_needed", return_value=object()),
    ):
        sync_issue_to_google_calendar.apply(args=(str(issue.id), str(create_user.id)), throw=True)

    build_calendar.return_value.events.return_value.delete.assert_called_once_with(
        calendarId="primary",
        eventId="google-event-id",
    )
    assert not GoogleCalendarEvent.objects.filter(issue=issue, user=create_user).exists()
