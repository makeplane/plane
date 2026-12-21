# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from rest_framework import status

from plane.db.models import Notification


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
