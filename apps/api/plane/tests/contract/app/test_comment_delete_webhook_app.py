# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""In-app comment delete queues an issue_comment deleted webhook."""

import time
import threading
from unittest import mock

import pytest
from django.db import connection, connections, transaction
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Issue, IssueComment, Project, ProjectMember, State

pytestmark = pytest.mark.contract


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="App Comment Webhook Project",
        identifier="ACW",
        workspace=workspace,
        created_by=create_user,
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def state(db, workspace, project):
    return State.objects.create(name="Todo", project=project, workspace=workspace, group="backlog", default=True)


@pytest.fixture
def issue(db, workspace, project, state, create_user):
    issue = Issue(name="App comment webhook issue", workspace=workspace, project=project, state=state)
    issue.save(created_by_id=create_user.id)
    return issue


@pytest.fixture
def comment(db, workspace, project, issue, create_user):
    return IssueComment.objects.create(
        issue=issue,
        project=project,
        workspace=workspace,
        actor=create_user,
        comment_html="<p>Delete me</p>",
    )


@pytest.mark.django_db
def test_app_comment_delete_queues_issue_comment_deleted_webhook(session_client, workspace, project, issue, comment):
    with (
        mock.patch("plane.app.views.issue.comment.issue_activity"),
        mock.patch("plane.app.views.issue.comment.webhook_activity") as webhook_activity,
    ):
        response = session_client.delete(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/comments/{comment.id}/"
        )

    assert response.status_code == status.HTTP_204_NO_CONTENT, response.data
    calls = [
        call
        for call in webhook_activity.delay.call_args_list
        if call.kwargs.get("verb") == "deleted" and call.kwargs.get("event") == "issue_comment"
    ]
    assert len(calls) == 1
    assert str(calls[0].kwargs["event_id"]) == str(comment.id)
    assert not IssueComment.objects.filter(pk=comment.id).exists()


def _wait_for_lock_waiters(count, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with connection.cursor() as cursor:
            # pg_locks is live; pg_stat_activity freezes inside this transaction.
            cursor.execute("SELECT count(DISTINCT pid) FROM pg_locks WHERE NOT granted")
            if cursor.fetchone()[0] >= count:
                return
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {count} lock waiters")


@pytest.mark.django_db(transaction=True)
def test_concurrent_app_comment_delete_queues_one_deleted_webhook(workspace, project, issue, comment, create_user):
    statuses = []
    errors = []

    def delete_comment():
        client = APIClient()
        client.force_authenticate(user=create_user)
        try:
            response = client.delete(
                f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/comments/{comment.id}/"
            )
            statuses.append(response.status_code)
        except Exception as exc:  # noqa: BLE001 - surface thread failures in the assertion
            errors.append(exc)
        finally:
            connections.close_all()

    with (
        mock.patch("plane.app.views.issue.comment.issue_activity"),
        mock.patch("plane.app.views.issue.comment.webhook_activity") as webhook_activity,
        mock.patch("plane.app.views.issue.comment.soft_delete_related_objects"),
    ):
        threads = [threading.Thread(target=delete_comment) for _ in range(2)]
        wait_error = None
        with transaction.atomic():
            IssueComment.all_objects.select_for_update().get(pk=comment.id)
            for thread in threads:
                thread.start()
            try:
                _wait_for_lock_waiters(2)
            except AssertionError as exc:
                wait_error = exc
        for thread in threads:
            thread.join(timeout=10)
            assert not thread.is_alive()
        if wait_error is not None:
            raise wait_error

    assert errors == []
    assert statuses == [status.HTTP_204_NO_CONTENT, status.HTTP_204_NO_CONTENT]
    calls = [
        call
        for call in webhook_activity.delay.call_args_list
        if call.kwargs.get("verb") == "deleted" and call.kwargs.get("event") == "issue_comment"
    ]
    assert len(calls) == 1
    assert str(calls[0].kwargs["event_id"]) == str(comment.id)
    assert IssueComment.all_objects.filter(pk=comment.id, deleted_at__isnull=False).count() == 1
