# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""``IssueActivityEndpoint`` without ``activity_type`` merges activities and comments.

It used to sort raw model instances with ``instance["created_at"]`` and raise
``TypeError: 'IssueActivity' object is not subscriptable`` (500).
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework import status

from plane.db.models import FileAsset, Issue, IssueActivity, IssueComment, Project, ProjectMember, State


@pytest.mark.contract
@pytest.mark.django_db
def test_history_merges_activities_and_comments_sorted(session_client, workspace, create_user):
    project = Project.objects.create(name="P", identifier="P", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    state = State.objects.create(name="Todo", project=project, group="backlog", default=True)
    issue = Issue.objects.create(name="I", workspace=workspace, project=project, state=state, created_by=create_user)
    IssueActivity.objects.create(
        issue=issue, project=project, workspace=workspace, actor=create_user, verb="created", field="state"
    )
    IssueComment.objects.create(
        issue=issue, project=project, workspace=workspace, actor=create_user, comment_html="<p>hi</p>"
    )

    response = session_client.get(f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/history/")

    assert response.status_code == status.HTTP_200_OK
    assert len(response.data) == 2
    created = [row["created_at"] for row in response.data]
    assert created == sorted(created)


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("activity_type", ["issue-property", "issue-comment", None])
def test_history_asset_queries_do_not_grow_with_rows(session_client, workspace, create_user, activity_type):
    project = Project.objects.create(name="P", identifier="P", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    issue = Issue.objects.create(name="I", project=project)
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/history/"
    params = {"activity_type": activity_type} if activity_type else {}

    def asset(kind, **owner):
        return FileAsset.objects.create(entity_type=kind, asset=f"{kind}.png", is_uploaded=True, **owner)

    kinds = FileAsset.EntityTypeContext
    create_user.avatar_asset = asset(kinds.USER_AVATAR, user=create_user)
    create_user.save(update_fields=["avatar_asset"])
    project.cover_image_asset = asset(kinds.PROJECT_COVER, project=project, workspace=workspace)
    project.save(update_fields=["cover_image_asset"])
    workspace.logo_asset = asset(kinds.WORKSPACE_LOGO, workspace=workspace)
    workspace.save(update_fields=["logo_asset"])

    counts = []
    for size in (1, 2):
        IssueActivity.objects.create(issue=issue, project=project, actor=create_user, field="state")
        IssueComment.objects.create(issue=issue, project=project, actor=create_user, comment_html="<p>hi</p>")
        with CaptureQueriesContext(connection) as queries:
            response = session_client.get(url, params)
        counts.append(len(queries))
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data) == (size if activity_type else 2 * size)
        for row in response.data:
            assert row["actor_detail"]["avatar_url"] == create_user.avatar_url
            assert row["project_detail"]["cover_image_url"] == project.cover_image_url
            assert row["workspace_detail"]["logo_url"] == workspace.logo_url

    assert counts[1] <= counts[0]
