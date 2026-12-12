# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A snoozed notification comes back to the inbox once its snooze time has passed.

The inbox list, the unread count and mark all as read treat a notification as snoozed
only while snoozed_till is in the future. Before, a notification whose snooze had ended
stayed under Snoozed for good: the inbox list left it out, the unread count never
counted it, and "Mark all as read" in the inbox marked still snoozed ones read.
"""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import Issue, Notification
from plane.tests.factories import ProjectFactory, ProjectMemberFactory


@pytest.fixture
def notifications(db, workspace, create_user):
    """One unread notification each: never snoozed, snoozed until tomorrow, snoozed until an hour ago."""
    project = ProjectFactory(workspace=workspace, identifier="SNZ")
    ProjectMemberFactory(project=project, member=create_user, role=20)
    now = timezone.now()
    snoozed_till = {"never": None, "snoozed": now + timedelta(days=1), "expired": now - timedelta(hours=1)}
    result = {}
    for kind, till in snoozed_till.items():
        issue = Issue.objects.create(name=f"{kind} item", workspace=workspace, project=project)
        result[kind] = Notification.objects.create(
            workspace=workspace,
            project=project,
            receiver=create_user,
            entity_identifier=issue.id,
            entity_name="issue",
            title=f"{kind} update",
            sender="in_app:issue_activities:subscribed",
            snoozed_till=till,
        )
    return result


def _kinds(notifications, ids):
    return {kind for kind, n in notifications.items() if str(n.pk) in ids}


def _read(notifications):
    return {kind for kind, n in notifications.items() if Notification.objects.get(pk=n.pk).read_at is not None}


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize(
    "snoozed, expected",
    [
        ("false", {"never", "expired"}),
        ("true", {"snoozed"}),
    ],
)
def test_list_shows_a_notification_whose_snooze_has_ended_in_the_inbox(
    session_client, workspace, notifications, snoozed, expected
):
    response = session_client.get(f"/api/workspaces/{workspace.slug}/users/notifications/", {"snoozed": snoozed})

    assert response.status_code == status.HTTP_200_OK
    assert _kinds(notifications, {str(n["id"]) for n in response.data}) == expected


@pytest.mark.contract
@pytest.mark.django_db
def test_unread_count_counts_a_notification_whose_snooze_has_ended(session_client, workspace, notifications):
    response = session_client.get(f"/api/workspaces/{workspace.slug}/users/notifications/unread/")

    assert response.status_code == status.HTTP_200_OK
    assert response.data["total_unread_notifications_count"] == 2


@pytest.mark.contract
@pytest.mark.django_db
def test_mention_count_counts_a_mention_whose_snooze_has_ended(session_client, workspace, notifications):
    now = timezone.now()
    for till in (now - timedelta(hours=1), now + timedelta(days=1)):
        Notification.objects.create(
            workspace=workspace,
            receiver=notifications["never"].receiver,
            entity_identifier=notifications["never"].entity_identifier,
            entity_name="issue",
            title="mention",
            sender="in_app:issue_activities:mentioned",
            snoozed_till=till,
        )

    response = session_client.get(f"/api/workspaces/{workspace.slug}/users/notifications/unread/")

    assert response.status_code == status.HTTP_200_OK
    assert response.data["mention_unread_notifications_count"] == 1


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize(
    "snoozed, expected",
    [
        (False, {"never", "expired"}),
        (True, {"snoozed"}),
    ],
)
def test_mark_all_read_marks_what_the_list_shows(session_client, workspace, notifications, snoozed, expected):
    response = session_client.post(
        f"/api/workspaces/{workspace.slug}/users/notifications/mark-all-read/",
        {"snoozed": snoozed, "archived": False},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    assert _read(notifications) == expected
