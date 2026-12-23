# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Comment HTML written through the v1 API is sanitized like the app API.

The v1 sanitizer sat on the response serializer, which never writes, so ``<script>``, ``onerror=``
and ``javascript:`` were stored verbatim, and the activity tasks received the raw request.
"""

import json
from unittest import mock

import pytest

from plane.db.models import Issue, IssueComment, Project, ProjectMember, State

UNSAFE = '<script>alert(1)</script><img src="x" onerror="alert(2)"><a href="javascript:alert(3)">x</a>'


def assert_clean(html, text):
    for marker in ("<script", "onerror", "javascript:"):
        assert marker not in html
    assert text in html


@pytest.fixture
def tasks():
    with (
        mock.patch("plane.api.views.issue.issue_activity") as issue_activity,
        mock.patch("plane.api.views.issue.model_activity") as model_activity,
    ):
        yield issue_activity, model_activity


@pytest.fixture
def issue(db, workspace, create_user):
    project = Project.objects.create(name="Board", identifier="BRD", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    state = State.objects.create(name="Todo", group="backlog", default=True, project=project, workspace=workspace)
    return Issue.objects.create(name="Item", project=project, workspace=workspace, state=state)


def comments_url(workspace, issue):
    return f"/api/v1/workspaces/{workspace.slug}/projects/{issue.project_id}/issues/{issue.id}/comments/"


def sent_html(task):
    data = task.delay.call_args.kwargs["requested_data"]
    return (json.loads(data) if isinstance(data, str) else data)["comment_html"]


@pytest.mark.contract
@pytest.mark.django_db
class TestV1CommentHtmlSanitize:
    def test_create(self, api_key_client, workspace, issue, tasks):
        response = api_key_client.post(
            comments_url(workspace, issue), {"comment_html": f"<p>before</p>{UNSAFE}"}, format="json"
        )

        assert response.status_code == 201, response.data
        assert_clean(IssueComment.objects.get(id=response.data["id"]).comment_html, "before")
        for task in tasks:
            assert_clean(sent_html(task), "before")

    def test_update(self, api_key_client, workspace, issue, tasks):
        comment = IssueComment.objects.create(
            issue=issue, project=issue.project, workspace=workspace, comment_html="<p>before</p>"
        )

        response = api_key_client.patch(
            f"{comments_url(workspace, issue)}{comment.id}/", {"comment_html": f"<p>after</p>{UNSAFE}"}, format="json"
        )

        assert response.status_code == 200, response.data
        comment.refresh_from_db()
        assert_clean(comment.comment_html, "after")
        for task in tasks:
            assert_clean(sent_html(task), "after")
