# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import Issue, IssueAssignee, IssueSubscriber, Notification, Project, State, WorkspaceMember


@pytest.fixture
def notifications(workspace, create_user):
    subscribed = Notification.objects.create(
        workspace=workspace,
        receiver=create_user,
        entity_name="issue",
        title="Subscribed",
        sender="in_app:issue_activities:subscribed",
    )
    mentioned = Notification.objects.create(
        workspace=workspace,
        receiver=create_user,
        entity_name="issue",
        title="Mentioned",
        sender="in_app:issue_activities:mentioned",
    )
    return subscribed, mentioned


@pytest.fixture
def issue_notifications(workspace, create_user):
    project = Project.objects.create(name="Inbox", identifier="INB", workspace=workspace)
    State.objects.create(name="Backlog", group="backlog", default=True, project=project, workspace=workspace)
    assigned, subscribed, other = (
        Issue.objects.create(name=n, project=project) for n in ("assigned", "subscribed", "other")
    )
    IssueAssignee.objects.create(issue=assigned, assignee=create_user, project=project, workspace=workspace)
    IssueSubscriber.objects.create(issue=subscribed, subscriber=create_user, project=project, workspace=workspace)
    return [
        Notification.objects.create(
            workspace=workspace,
            receiver=create_user,
            entity_name="issue",
            entity_identifier=issue.id,
            title=issue.name,
            sender="in_app:issue_activities:subscribed",
        )
        for issue in (assigned, subscribed, other)
    ]


def read_titles(notifications):
    for notification in notifications:
        notification.refresh_from_db()
    return sorted(n.title for n in notifications if n.read_at)


@pytest.mark.contract
@pytest.mark.django_db
class TestMarkAllReadNotifications:
    def get_url(self, workspace):
        return f"/api/workspaces/{workspace.slug}/users/notifications/mark-all-read/"

    def test_mentions_tab_only_marks_mentions(self, session_client, workspace, notifications):
        subscribed, mentioned = notifications

        response = session_client.post(self.get_url(workspace), {"mentioned": True}, format="json")

        assert response.status_code == status.HTTP_200_OK
        subscribed.refresh_from_db()
        mentioned.refresh_from_db()
        assert mentioned.read_at is not None
        assert subscribed.read_at is None

    def test_all_tab_does_not_mark_mentions(self, session_client, workspace, notifications):
        subscribed, mentioned = notifications

        response = session_client.post(self.get_url(workspace), {"mentioned": False}, format="json")

        assert response.status_code == status.HTTP_200_OK
        subscribed.refresh_from_db()
        mentioned.refresh_from_db()
        assert subscribed.read_at is not None
        assert mentioned.read_at is None

    def test_marks_everything_when_tab_is_not_sent(self, session_client, workspace, notifications):
        subscribed, mentioned = notifications

        response = session_client.post(self.get_url(workspace), {}, format="json")

        assert response.status_code == status.HTTP_200_OK
        subscribed.refresh_from_db()
        mentioned.refresh_from_db()
        assert subscribed.read_at is not None
        assert mentioned.read_at is not None

    def test_mentioned_sent_as_form_string(self, session_client, workspace, notifications):
        subscribed, mentioned = notifications

        response = session_client.post(self.get_url(workspace), {"mentioned": "true"})

        assert response.status_code == status.HTTP_200_OK
        subscribed.refresh_from_db()
        mentioned.refresh_from_db()
        assert mentioned.read_at is not None
        assert subscribed.read_at is None

    def test_rejects_invalid_mentioned(self, session_client, workspace, notifications):
        subscribed, mentioned = notifications

        response = session_client.post(self.get_url(workspace), {"mentioned": "yes"}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        subscribed.refresh_from_db()
        mentioned.refresh_from_db()
        assert subscribed.read_at is None
        assert mentioned.read_at is None

    def test_only_marks_selected_types(self, session_client, workspace, issue_notifications):
        response = session_client.post(self.get_url(workspace), {"type": "assigned,subscribed"}, format="json")

        assert response.status_code == status.HTTP_200_OK
        assert read_titles(issue_notifications) == ["assigned", "subscribed"]

    def test_subscribed_skips_assigned_issues(self, session_client, workspace, create_user, issue_notifications):
        issue = Issue.objects.get(name="subscribed")
        IssueAssignee.objects.create(issue=issue, assignee=create_user, project=issue.project, workspace=workspace)

        response = session_client.post(self.get_url(workspace), {"type": "subscribed"}, format="json")

        assert response.status_code == status.HTTP_200_OK
        assert read_titles(issue_notifications) == []

    def test_watching_still_marks_subscribed_issues(self, session_client, workspace, issue_notifications):
        response = session_client.post(self.get_url(workspace), {"type": "watching"}, format="json")

        assert response.status_code == status.HTTP_200_OK
        assert read_titles(issue_notifications) == ["subscribed"]

    def test_guest_created_keeps_other_types(self, session_client, workspace, create_user, issue_notifications):
        WorkspaceMember.objects.filter(workspace=workspace, member=create_user).update(role=5)

        response = session_client.post(self.get_url(workspace), {"type": "assigned,created"}, format="json")

        assert response.status_code == status.HTTP_200_OK
        assert read_titles(issue_notifications) == ["assigned"]

    def test_returns_unread_counts_after_marking(self, session_client, workspace, notifications):
        response = session_client.post(self.get_url(workspace), {"mentioned": True}, format="json")

        assert response.status_code == status.HTTP_200_OK
        assert response.data["total_unread_notifications_count"] == 1
        assert response.data["mention_unread_notifications_count"] == 0


@pytest.mark.contract
@pytest.mark.django_db
def test_unread_count_skips_archived_and_snoozed(session_client, workspace, create_user, notifications):
    for title, extra in (("Archived", {"archived_at": timezone.now()}), ("Snoozed", {"snoozed_till": timezone.now()})):
        Notification.objects.create(
            workspace=workspace, receiver=create_user, entity_name="issue", title=title, sender="in_app", **extra
        )

    response = session_client.get(f"/api/workspaces/{workspace.slug}/users/notifications/unread/")

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {"total_unread_notifications_count": 1, "mention_unread_notifications_count": 1}
