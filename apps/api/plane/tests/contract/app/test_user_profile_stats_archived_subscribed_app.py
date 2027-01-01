# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Subscribed work item count on profile stats excludes archived issues."""

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import Issue, IssueSubscriber, Project, ProjectMember, State


@pytest.mark.contract
@pytest.mark.django_db
def test_subscribed_count_excludes_archived_issues(session_client, workspace, create_user):
    project = Project.objects.create(name="P", identifier="P", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    state = State.objects.create(name="Todo", project=project, group="unstarted", default=True)
    issues = [
        Issue.objects.create(
            name=f"Issue {index}",
            workspace=workspace,
            project=project,
            state=state,
            created_by=create_user,
        )
        for index in range(2)
    ]
    for issue in issues:
        IssueSubscriber.objects.create(issue=issue, subscriber=create_user, project=project, workspace=workspace)

    url = f"/api/workspaces/{workspace.slug}/user-stats/{create_user.id}/"
    response = session_client.get(url)
    assert response.status_code == status.HTTP_200_OK
    assert response.data["subscribed_issues"] == 2

    issues[0].archived_at = timezone.now()
    issues[0].save(update_fields=["archived_at"])

    response = session_client.get(url)
    assert response.status_code == status.HTTP_200_OK
    assert response.data["subscribed_issues"] == 1