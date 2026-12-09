# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Comment HTML written through the v1 API is sanitized like the app API.

The v1 sanitizer sat on the response serializer, which never writes, so ``<script>``, ``onerror=``
and ``javascript:`` were stored verbatim. Public-board comments (which v1 comments are also served
to) already go through the app serializer; their test guards that path.
"""

from unittest import mock

import pytest

from plane.db.models import DeployBoard, Issue, IssueComment, Project, ProjectMember, State

PAYLOAD = '<p>hi</p><script>alert(1)</script><img src="x" onerror="alert(2)"><a href="javascript:alert(3)">x</a>'


def assert_clean(html):
    for marker in ("<script", "onerror", "javascript:"):
        assert marker not in html
    assert "hi" in html


@pytest.fixture(autouse=True)
def _no_activity():
    with mock.patch("plane.api.views.issue.issue_activity"), mock.patch("plane.space.views.issue.issue_activity"):
        yield


@pytest.fixture
def issue(db, workspace, create_user):
    project = Project.objects.create(name="Board", identifier="BRD", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    state = State.objects.create(name="Todo", group="backlog", default=True, project=project, workspace=workspace)
    return Issue.objects.create(name="Item", project=project, workspace=workspace, state=state)


@pytest.fixture
def anchor(issue):
    board = DeployBoard.objects.create(
        entity_name="project",
        entity_identifier=issue.project_id,
        project=issue.project,
        workspace=issue.workspace,
        is_comments_enabled=True,
    )
    return board.anchor


@pytest.mark.contract
@pytest.mark.django_db
class TestCommentHtmlSanitize:
    def test_v1_create_and_update(self, api_key_client, workspace, issue):
        url = f"/api/v1/workspaces/{workspace.slug}/projects/{issue.project_id}/issues/{issue.id}/comments/"

        response = api_key_client.post(url, {"comment_html": PAYLOAD}, format="json")
        assert response.status_code == 201, response.data
        comment = IssueComment.objects.get(id=response.data["id"])
        assert_clean(comment.comment_html)

        response = api_key_client.patch(f"{url}{comment.id}/", {"comment_html": PAYLOAD}, format="json")
        assert response.status_code == 200, response.data
        comment.refresh_from_db()
        assert_clean(comment.comment_html)

    def test_public_board_create_and_update(self, session_client, issue, anchor):
        url = f"/api/public/anchor/{anchor}/issues/{issue.id}/comments/"

        response = session_client.post(url, {"comment_html": PAYLOAD}, format="json")
        assert response.status_code == 201, response.data
        comment = IssueComment.objects.get(id=response.data["id"])
        assert_clean(comment.comment_html)

        response = session_client.patch(f"{url}{comment.id}/", {"comment_html": PAYLOAD}, format="json")
        assert response.status_code == 200, response.data
        comment.refresh_from_db()
        assert_clean(comment.comment_html)
