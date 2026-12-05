# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import logging
import os
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

logger = logging.getLogger("plane")


def _get_credentials(token_obj):
    """Build a google.oauth2.credentials.Credentials from our stored token."""
    from google.oauth2.credentials import Credentials

    return Credentials(
        token=token_obj.access_token,
        refresh_token=token_obj.refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ.get("GOOGLE_CALENDAR_CLIENT_ID"),
        client_secret=os.environ.get("GOOGLE_CALENDAR_CLIENT_SECRET"),
    )


def _refresh_if_needed(token_obj):
    """Refresh the access token if it has expired or is about to expire."""
    from google.auth.transport.requests import Request

    creds = _get_credentials(token_obj)
    if timezone.now() >= token_obj.token_expiry - timedelta(minutes=5):
        creds.refresh(Request())
        token_obj.access_token = creds.token
        token_obj.token_expiry = timezone.now() + timedelta(
            seconds=creds.expiry.timestamp() - timezone.now().timestamp()
        )
        token_obj.save(update_fields=["access_token", "token_expiry"])
    return creds


def _build_event_body(issue):
    """Build the Google Calendar event dict for a Plane issue."""
    project = issue.project
    title = f"[{project.identifier}-{issue.sequence_id}] {issue.name}"
    start_date = str(issue.start_date) if issue.start_date else str(issue.target_date)
    # Google Calendar all-day events: end date is exclusive, so add 1 day
    from datetime import timedelta as td

    end_date = str(issue.target_date + td(days=1))
    return {
        "summary": title,
        "description": f"Plane work item: {title}",
        "start": {"date": start_date},
        "end": {"date": end_date},
    }


def queue_issue_google_calendar_sync(issue_id, additional_user_ids=()):
    """Queue syncs for current assignees and users with mapped calendar events."""
    from plane.db.models import GoogleCalendarEvent, GoogleCalendarToken, IssueAssignee

    user_ids = set(IssueAssignee.objects.filter(issue_id=issue_id).values_list("assignee_id", flat=True))
    user_ids.update(GoogleCalendarEvent.objects.filter(issue_id=issue_id).values_list("user_id", flat=True))
    user_ids.update(user_id for user_id in additional_user_ids if user_id)

    connected_user_ids = GoogleCalendarToken.objects.filter(user_id__in=user_ids).values_list("user_id", flat=True)
    for user_id in connected_user_ids:
        sync_issue_to_google_calendar.delay(str(issue_id), str(user_id))


def queue_google_calendar_sync_for_issues(issue_ids):
    """Queue syncs for a collection of issues, including deleted issues with mapped events."""
    for issue_id in issue_ids:
        queue_issue_google_calendar_sync(issue_id)


@shared_task(bind=True, max_retries=5, default_retry_delay=60)
def sync_issue_to_google_calendar(self, issue_id, user_id):
    """
    Sync a single Plane issue to Google Calendar for a user.
    Called asynchronously — never blocks issue saves.
    Handles: create, update (move), delete (no due date / unassigned / deleted).
    """
    try:
        from googleapiclient.discovery import build as gcal_build
        from plane.db.models import GoogleCalendarToken, GoogleCalendarEvent, Issue, IssueAssignee

        # Fetch token — if user hasn't connected, silently exit
        try:
            token_obj = GoogleCalendarToken.objects.get(user_id=user_id)
        except GoogleCalendarToken.DoesNotExist:
            return

        # Fetch issue (may have been deleted)
        issue = Issue.all_objects.filter(pk=issue_id).select_related("project").first()

        # Determine if we should have an event:
        # - issue must exist, not deleted, have a target_date, and user must be assigned
        should_have_event = (
            issue is not None
            and issue.deleted_at is None
            and issue.target_date is not None
            and IssueAssignee.objects.filter(issue_id=issue_id, assignee_id=user_id).exists()
        )

        # Get existing event mapping
        event_mapping = GoogleCalendarEvent.objects.filter(user_id=user_id, issue_id=issue_id).first()

        creds = _refresh_if_needed(token_obj)
        service = gcal_build("calendar", "v3", credentials=creds)

        if not should_have_event:
            # Delete the event if it exists
            if event_mapping:
                try:
                    service.events().delete(calendarId="primary", eventId=event_mapping.google_event_id).execute()
                except Exception as error:
                    response_status = getattr(getattr(error, "resp", None), "status", None)
                    if response_status not in (404, 410):
                        raise self.retry(exc=error)
                event_mapping.delete()
            return

        event_body = _build_event_body(issue)

        if event_mapping:
            # Update existing event
            service.events().update(
                calendarId="primary",
                eventId=event_mapping.google_event_id,
                body=event_body,
            ).execute()
        else:
            # Create new event
            created = service.events().insert(calendarId="primary", body=event_body).execute()
            GoogleCalendarEvent.objects.create(
                user_id=user_id,
                issue_id=issue_id,
                google_event_id=created["id"],
            )

    except Exception as e:
        logger.warning("google_calendar_sync failed for issue=%s user=%s: %s", issue_id, user_id, e)
        raise
