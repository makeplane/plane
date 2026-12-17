# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for issue #10674: work item mutations during a RabbitMQ outage.

Verifies that when RabbitMQ is down or restarting:
1. Creating, updating, commenting on, and deleting a work item through ``/api/v1/``
   return their expected ``2xx`` responses rather than ``500``, with pending
   activity/webhook/soft-delete tasks persisted atomically in ``TaskOutbox``.
2. When RabbitMQ recovers and ``flush_task_outbox`` replays pending entries,
   ``IssueActivity`` records (including ``created``) are written exactly once
   and ``TaskOutbox`` rows are permanently deleted.
3. If the DB mutation inside ``outbox_atomic()`` rolls back, no ``TaskOutbox``
   row is persisted or dispatched.
"""

from unittest import mock

import pytest
from rest_framework import status

from plane.bgtasks.outbox_task import flush_task_outbox, run_outbox_task
from plane.db.models import (
    Issue,
    IssueActivity,
    IssueComment,
    Project,
    ProjectMember,
    State,
    TaskOutbox,
)


@pytest.fixture
def project_with_states(db, workspace, create_user):
    project = Project.objects.create(
        name="Outbox Project",
        identifier="OUT",
        workspace=workspace,
        created_by=create_user,
    )
    ProjectMember.objects.create(
        project=project,
        workspace=workspace,
        member=create_user,
        role=20,
        is_active=True,
    )
    todo_state = State.objects.create(
        name="Todo",
        color="#333333",
        group="backlog",
        default=True,
        project=project,
        workspace=workspace,
        created_by=create_user,
    )
    done_state = State.objects.create(
        name="Done",
        color="#00aa00",
        group="completed",
        default=False,
        project=project,
        workspace=workspace,
        created_by=create_user,
    )
    return project, todo_state, done_state


def _drain_outbox_in_process():
    """Simulate RabbitMQ recovery: flush pending outbox rows into an in-process worker."""
    dispatched_ids = []

    def fake_apply_async(args, retry=False):
        dispatched_ids.append(args[0])

    with (
        mock.patch("plane.bgtasks.outbox_task.run_outbox_task.delay", new=lambda *a, **k: None),
        mock.patch("plane.bgtasks.outbox_task.run_outbox_task.apply_async", side_effect=fake_apply_async),
    ):
        flush_task_outbox()

    with (
        mock.patch("plane.bgtasks.issue_activities_task.notifications"),
        mock.patch("plane.bgtasks.issue_activities_task.redis_instance"),
        mock.patch("plane.bgtasks.webhook_task.webhook_activity"),
    ):
        for entry_id in dispatched_ids:
            run_outbox_task(entry_id)


@pytest.mark.contract
class TestIssueOutboxDuringRabbitMQOutage:
    def _issues_url(self, workspace_slug, project_id):
        return f"/api/v1/workspaces/{workspace_slug}/projects/{project_id}/issues/"

    def _issue_detail_url(self, workspace_slug, project_id, issue_id):
        return f"/api/v1/workspaces/{workspace_slug}/projects/{project_id}/issues/{issue_id}/"

    def _comments_url(self, workspace_slug, project_id, issue_id):
        return f"/api/v1/workspaces/{workspace_slug}/projects/{project_id}/issues/{issue_id}/comments/"

    @pytest.mark.django_db(transaction=True)
    def test_create_during_rabbitmq_outage_returns_201_and_replays_created_activity(
        self, api_key_client, workspace, project_with_states
    ):
        project, _, _ = project_with_states
        url = self._issues_url(workspace.slug, project.id)

        with (
            mock.patch("plane.bgtasks.outbox_task.run_outbox_task.delay", new=lambda *a, **k: None),
            mock.patch(
                "plane.bgtasks.outbox_task.run_outbox_task.apply_async",
                side_effect=ConnectionError("RabbitMQ unreachable"),
            ),
        ):
            response = api_key_client.post(
                url,
                {
                    "name": "Created During Outage",
                    "external_id": "ext-10674",
                    "external_source": "hydo-test",
                },
                format="json",
            )

        assert response.status_code == status.HTTP_201_CREATED, f"Got {response.status_code}: {response.data!r}"
        issue_id = response.data["id"]
        assert Issue.objects.filter(pk=issue_id).exists()

        # Both issue_activity and model_activity were persisted in TaskOutbox with dispatched_at=None.
        pending = list(TaskOutbox.objects.order_by("created_at"))
        assert len(pending) == 2
        assert all(row.dispatched_at is None for row in pending)
        assert {row.task_name for row in pending} == {
            "plane.bgtasks.issue_activities_task.issue_activity",
            "plane.bgtasks.webhook_task.model_activity",
        }
        assert IssueActivity.objects.filter(issue_id=issue_id, verb="created").count() == 0

        # Simulate RabbitMQ recovery and outbox replay.
        _drain_outbox_in_process()

        assert TaskOutbox.objects.count() == 0
        assert (
            IssueActivity.objects.filter(
                issue_id=issue_id,
                verb="created",
                field__isnull=True,
            ).count()
            == 1
        )

    @pytest.mark.django_db(transaction=True)
    def test_update_comment_and_delete_during_rabbitmq_outage_recover_activities(
        self, api_key_client, workspace, project_with_states
    ):
        project, _, done_state = project_with_states

        with (
            mock.patch("plane.bgtasks.outbox_task.run_outbox_task.delay", new=lambda *a, **k: None),
            mock.patch(
                "plane.bgtasks.outbox_task.run_outbox_task.apply_async",
                side_effect=ConnectionError("RabbitMQ unreachable"),
            ),
        ):
            create_resp = api_key_client.post(
                self._issues_url(workspace.slug, project.id),
                {"name": "Lifecycle Item"},
                format="json",
            )
            assert create_resp.status_code == status.HTTP_201_CREATED
            issue_id = create_resp.data["id"]

            patch_resp = api_key_client.patch(
                self._issue_detail_url(workspace.slug, project.id, issue_id),
                {"state": str(done_state.id)},
                format="json",
            )
            assert patch_resp.status_code == status.HTTP_200_OK

            comment_resp = api_key_client.post(
                self._comments_url(workspace.slug, project.id, issue_id),
                {"comment_html": "<p>Outage comment</p>"},
                format="json",
            )
            assert comment_resp.status_code == status.HTTP_201_CREATED
            assert IssueComment.objects.filter(pk=comment_resp.data["id"]).exists()

            delete_resp = api_key_client.delete(self._issue_detail_url(workspace.slug, project.id, issue_id))
            assert delete_resp.status_code == status.HTTP_204_NO_CONTENT

        # Work item is soft-deleted, and all queued tasks wait in TaskOutbox.
        assert not Issue.objects.filter(pk=issue_id).exists()
        assert Issue.all_objects.filter(pk=issue_id, deleted_at__isnull=False).exists()
        assert TaskOutbox.objects.count() >= 7

        # Replay everything once RabbitMQ comes back online.
        _drain_outbox_in_process()

        assert TaskOutbox.objects.count() == 0
        # Even though the work item was soft-deleted during the outage, its created,
        # state-change, comment, and deleted activities are all recorded cleanly.
        assert IssueActivity.objects.filter(issue_id=issue_id, verb="created", field__isnull=True).count() == 1
        assert IssueActivity.objects.filter(issue_id=issue_id, field="state").count() == 1
        assert IssueActivity.objects.filter(issue_id=issue_id, field="comment", verb="created").count() == 1
        assert IssueActivity.objects.filter(issue_id=issue_id, field="issue", verb="deleted").count() == 1

    @pytest.mark.django_db
    def test_rollback_discards_outbox_entries(self, api_key_client, workspace, project_with_states):
        project, _, _ = project_with_states
        url = self._issues_url(workspace.slug, project.id)

        with mock.patch(
            "plane.api.views.issue.enqueue_outbox_task",
            side_effect=RuntimeError("forced failure inside atomic block"),
        ):
            response = api_key_client.post(url, {"name": "Should Roll Back"}, format="json")

        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert not Issue.objects.filter(name="Should Roll Back").exists()
        assert TaskOutbox.objects.count() == 0
