# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unsubscribing from a work item succeeds when the user is already unsubscribed, as with a second open tab."""

from uuid import uuid4

import pytest
from django.urls import reverse
from rest_framework import status

from plane.db.models import Issue, IssueSubscriber, Project, ProjectMember, User


@pytest.fixture
def issue(db, workspace, create_user):
    project = Project.objects.create(name="Subscriptions", identifier="SUBS", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return Issue.objects.create(name="Work item", project=project, workspace=workspace)


@pytest.fixture
def url(workspace, issue):
    return reverse(
        "project-issue-subscribers",
        kwargs={"slug": workspace.slug, "project_id": issue.project_id, "issue_id": issue.id},
    )


@pytest.mark.contract
class TestWorkItemUnsubscribe:
    @pytest.mark.django_db
    def test_second_unsubscribe_succeeds(self, session_client, create_user, issue, url, mock_celery):
        IssueSubscriber.objects.create(issue=issue, subscriber=create_user, project=issue.project)

        first = session_client.delete(url)
        second = session_client.delete(url)

        assert first.status_code == status.HTTP_204_NO_CONTENT
        assert second.status_code == status.HTTP_204_NO_CONTENT
        assert session_client.get(url).data == {"subscribed": False}

    @pytest.mark.django_db
    def test_other_subscribers_are_kept(self, session_client, issue, url):
        other = User.objects.create(email="other@plane.so", username="other")
        IssueSubscriber.objects.create(issue=issue, subscriber=other, project=issue.project)

        response = session_client.delete(url)

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert IssueSubscriber.objects.filter(issue=issue, subscriber=other).exists()

    @pytest.mark.django_db
    def test_unknown_work_item_is_not_found(self, session_client, workspace, issue):
        url = reverse(
            "project-issue-subscribers",
            kwargs={"slug": workspace.slug, "project_id": issue.project_id, "issue_id": uuid4()},
        )

        response = session_client.delete(url)

        assert response.status_code == status.HTTP_404_NOT_FOUND
