# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for the per-user auto-subscribe preferences."""

import pytest
from rest_framework import status

from plane.db.models import Issue, IssueSubscriber, Project, ProjectMember, UserNotificationPreference

pytestmark = [pytest.mark.contract, pytest.mark.django_db]

PREF_URL = "/api/users/me/notification-preferences/"

AUTO_SUBSCRIBE_FIELDS = (
    "auto_subscribe_create",
    "auto_subscribe_edit",
    "auto_subscribe_comment",
    "auto_subscribe_assign",
    "auto_subscribe_mention",
)


def test_new_user_gets_auto_subscribe_defaults(session_client):
    data = session_client.get(PREF_URL).json()

    for field in AUTO_SUBSCRIBE_FIELDS:
        assert data[field] is True
    assert data["auto_unsubscribe_unassign"] is False


def test_patch_updates_auto_subscribe_field(session_client, create_user):
    response = session_client.patch(
        PREF_URL, {"auto_subscribe_edit": False, "auto_unsubscribe_unassign": True}, format="json"
    )

    assert response.status_code == status.HTTP_200_OK
    preference = UserNotificationPreference.objects.get(user=create_user)
    assert preference.auto_subscribe_edit is False
    assert preference.auto_unsubscribe_unassign is True


@pytest.fixture
def context(workspace, create_user):
    project = Project.objects.create(name="Auto", identifier="AUTO", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, workspace=workspace, member=create_user, role=20)
    return Issue.objects.create(name="Auto issue", project=project, workspace=workspace)


def _issue_url(workspace, context):
    return f"/api/workspaces/{workspace.slug}/projects/{context.project_id}/issues/{context.id}/"


def test_subscribe_endpoint_marks_subscription_manual(session_client, workspace, create_user, context):
    response = session_client.post(_issue_url(workspace, context) + "subscribe/")

    assert response.status_code == status.HTTP_201_CREATED
    assert IssueSubscriber.objects.get(issue=context, subscriber=create_user).is_manual is True


def test_adding_subscriber_marks_subscription_manual(session_client, workspace, create_user, context):
    response = session_client.post(
        _issue_url(workspace, context) + "issue-subscribers/", {"subscriber": str(create_user.id)}, format="json"
    )

    assert response.status_code == status.HTTP_201_CREATED
    assert IssueSubscriber.objects.get(issue=context, subscriber=create_user).is_manual is True
