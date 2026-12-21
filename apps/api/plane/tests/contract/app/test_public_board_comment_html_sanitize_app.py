# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Public-board comments are sanitized by the app serializer; this guards that path."""

from unittest import mock

import pytest

from plane.db.models import DeployBoard, Issue, IssueComment, Project, ProjectMember, State

UNSAFE = '<script>alert(1)</script><img src="x" onerror="alert(2)"><a href="javascript:alert(3)">x</a>'


def assert_clean(html, text):
    for marker in ("<script", "onerror", "javascript:"):
        assert marker not in html
    assert text in html


@pytest.fixture(autouse=True)
def _no_activity(mock_celery):
    with mock.patch("plane.space.views.issue.issue_activity"):
        yield


@pytest.fixture
def issue(db, workspace, create_user):
    project = Project.objects.create(name="Board", identifier="BRD", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    state = State.objects.create(name="Todo", group="backlog", default=True, project=project, workspace=workspace)
    return Issue.objects.create(name="Item", project=project, workspace=workspace, state=state)


@pytest.fixture
def url(issue):
    board = DeployBoard.objects.create(
        entity_name="project",
        entity_identifier=issue.project_id,
        project=issue.project,
        workspace=issue.workspace,
        is_comments_enabled=True,
    )
    return f"/api/public/anchor/{board.anchor}/issues/{issue.id}/comments/"


@pytest.mark.contract
@pytest.mark.django_db
class TestPublicBoardCommentHtmlSanitize:
    def test_create(self, session_client, url):
        response = session_client.post(url, {"comment_html": f"<p>before</p>{UNSAFE}"}, format="json")

        assert response.status_code == 201, response.data
        assert_clean(IssueComment.objects.get(id=response.data["id"]).comment_html, "before")

    def test_update(self, session_client, url):
        comment_id = session_client.post(url, {"comment_html": "<p>before</p>"}, format="json").data["id"]

        response = session_client.patch(f"{url}{comment_id}/", {"comment_html": f"<p>after</p>{UNSAFE}"}, format="json")

        assert response.status_code == 200, response.data
        assert_clean(IssueComment.objects.get(id=comment_id).comment_html, "after")
