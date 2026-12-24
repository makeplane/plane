# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Publishing a draft announces the new work item like creating one directly.

``IssueViewSet.create`` sends the work item webhook and records the first
description version. ``create_draft_to_issue`` did neither, so integrations
never heard about published drafts and their original description was lost on
the first edit.
"""

from unittest import mock

import pytest
from rest_framework import status

from plane.bgtasks.issue_description_version_task import issue_description_version_task
from plane.bgtasks.webhook_task import model_activity, webhook_activity
from plane.db.models import (
    DraftIssue,
    Issue,
    IssueDescriptionVersion,
    Label,
    Project,
    ProjectMember,
    Webhook,
)


@pytest.fixture(autouse=True)
def sent(db):
    """Run the webhook and version tasks inline; yields the mock that would do the HTTP delivery."""
    with (
        mock.patch("plane.app.views.workspace.draft.issue_activity"),
        mock.patch("plane.app.views.workspace.draft.base_host", return_value="http://testserver"),
        mock.patch("plane.db.mixins.soft_delete_related_objects"),
        mock.patch.object(model_activity, "delay", side_effect=model_activity),
        mock.patch.object(webhook_activity, "delay", side_effect=webhook_activity),
        mock.patch.object(issue_description_version_task, "delay", side_effect=issue_description_version_task),
        mock.patch("plane.bgtasks.webhook_task.webhook_send_task.delay") as send,
    ):
        yield send


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Drafts", identifier="DRF", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def draft(workspace, project, create_user):
    draft = DraftIssue(name="Draft", workspace=workspace, project=project)
    draft.save(created_by_id=create_user.id)
    return draft


@pytest.fixture
def webhook(workspace):
    return Webhook.objects.create(workspace=workspace, url="https://hooks.example.com/plane", issue=True)


def publish(client, workspace, draft, **data):
    return client.post(
        f"/api/workspaces/{workspace.slug}/draft-to-issue/{draft.id}/",
        {"name": "Published", "description_html": "<p>First text</p>", **data},
        format="json",
    )


@pytest.mark.contract
@pytest.mark.django_db
class TestDraftPublish:
    def test_sends_the_created_webhook(self, session_client, workspace, project, draft, webhook, create_user, sent):
        label = Label.objects.create(name="bug", project=project, workspace=workspace)

        response = publish(session_client, workspace, draft, label_ids=[str(label.id)])

        assert response.status_code == status.HTTP_201_CREATED, response.data
        issue = Issue.objects.get(name="Published")
        sent.assert_called_once()
        delivery = sent.call_args.kwargs
        assert (delivery["webhook_id"], delivery["event"], delivery["action"]) == (webhook.id, "issue", "created")
        assert str(delivery["event_data"]["id"]) == str(issue.id)
        assert [item["name"] for item in delivery["event_data"]["labels"]] == ["bug"]
        assert str(delivery["activity"]["actor"]["id"]) == str(create_user.id)

    def test_records_the_first_description_version(self, session_client, workspace, draft, create_user):
        response = publish(session_client, workspace, draft)

        assert response.status_code == status.HTTP_201_CREATED, response.data
        version = IssueDescriptionVersion.objects.get(issue__name="Published")
        assert version.description_html == "<p>First text</p>"
        assert version.owned_by_id == create_user.id

    def test_a_refused_publish_sends_nothing(self, session_client, workspace, draft, webhook, sent):
        response = publish(session_client, workspace, draft, name="x" * 256)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        sent.assert_not_called()
        assert not IssueDescriptionVersion.objects.exists()
