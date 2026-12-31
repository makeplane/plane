# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for issue #10674: work item mutations during a RabbitMQ outage.

Verifies that when RabbitMQ is down or restarting:
1. Creating, updating, commenting on, and deleting a work item through ``/api/v1/``
   return their expected ``2xx`` responses rather than ``500``, with pending
   activity/webhook/soft-delete tasks persisted atomically in ``TaskOutbox``.
2. When RabbitMQ recovers and ``flush_task_outbox`` replays pending entries,
   ``IssueActivity`` records (including ``created``, ``assignees``, ``state``,
   ``comment``, and ``deleted``) and child notification/webhook tasks are
   recorded exactly once and ``TaskOutbox`` rows are permanently deleted.
3. Webhook intents are bound to the immutable ``workspace_id`` even if a
   workspace slug is renamed and reused before replay.
4. If the DB mutation inside ``outbox_atomic()`` rolls back after inserting a
   ``TaskOutbox`` row, both the issue and outbox row roll back without publishing.
"""

from unittest import mock

import pytest
from rest_framework import status

from plane.bgtasks.outbox_task import enqueue_outbox_task as real_enqueue_outbox_task
from plane.bgtasks.outbox_task import flush_task_outbox, run_outbox_task
from plane.db.models import (
    Issue,
    IssueActivity,
    IssueComment,
    Project,
    ProjectMember,
    State,
    TaskOutbox,
    User,
    Webhook,
    Workspace,
    WorkspaceMember,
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


def _drain_outbox_in_process(max_rounds: int = 10):
    """Simulate RabbitMQ recovery across parent and durable child outbox entries."""
    queued_ids = []

    def fake_apply_async(args, **options):
        queued_ids.append(args[0])

    with (
        mock.patch("plane.bgtasks.issue_activities_task.redis_instance"),
        mock.patch("plane.bgtasks.notification_task.notifications.run") as mock_notifications_run,
        mock.patch("plane.bgtasks.webhook_task.webhook_send_task.apply_async") as mock_webhook_send_async,
        mock.patch("plane.bgtasks.outbox_task.run_outbox_task.delay", new=lambda *a, **k: None),
        mock.patch("plane.bgtasks.outbox_task.run_outbox_task.apply_async", side_effect=fake_apply_async),
    ):
        for _ in range(max_rounds):
            flush_task_outbox()
            if not queued_ids:
                break
            batch = list(queued_ids)
            queued_ids.clear()
            for entry_id in batch:
                run_outbox_task(entry_id)

        return mock_notifications_run, mock_webhook_send_async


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
        self, api_key_client, workspace, project_with_states, create_user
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
                    "assignees": [str(create_user.id)],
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

        # Simulate RabbitMQ failing again right when the child notification task tries
        # to publish on_commit during the first replay wave: parent activity writes
        # must NOT duplicate when the child notification outbox entry replays later.
        first_wave_ids = [str(row.id) for row in pending]
        with (
            mock.patch("plane.bgtasks.issue_activities_task.redis_instance"),
            mock.patch("plane.bgtasks.outbox_task.run_outbox_task.delay", new=lambda *a, **k: None),
            mock.patch(
                "plane.bgtasks.outbox_task.run_outbox_task.apply_async",
                side_effect=ConnectionError("RabbitMQ dropped during child publish"),
            ),
        ):
            for entry_id in first_wave_ids:
                run_outbox_task(entry_id)

        # Parent entries are consumed, and child notification + webhook_activity entries wait in TaskOutbox.
        remaining_names = set(TaskOutbox.objects.values_list("task_name", flat=True))
        assert "plane.bgtasks.notification_task.notifications" in remaining_names
        assert "plane.bgtasks.issue_activities_task.issue_activity" not in remaining_names

        # Drain remaining child outbox tasks once RabbitMQ recovers.
        mock_notifications_run, _ = _drain_outbox_in_process()

        assert TaskOutbox.objects.count() == 0
        assert IssueActivity.objects.filter(issue_id=issue_id, verb="created", field__isnull=True).count() == 1
        mock_notifications_run.assert_called_once()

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
        # The deleted webhook is persisted with the delete instead of being lost with the broker.
        deleted_webhooks = TaskOutbox.objects.filter(
            task_name="plane.bgtasks.webhook_task.webhook_activity", task_kwargs__verb="deleted"
        )
        assert [row.task_kwargs["event_id"] for row in deleted_webhooks] == [str(issue_id)]

        # Replay everything once RabbitMQ comes back online.
        _drain_outbox_in_process()

        assert TaskOutbox.objects.count() == 0
        # Even though the work item was soft-deleted during the outage, its created,
        # state-change, comment, and deleted activities are all recorded once.
        assert IssueActivity.objects.filter(issue_id=issue_id, verb="created", field__isnull=True).count() == 1
        assert IssueActivity.objects.filter(issue_id=issue_id, field="state").count() == 1
        assert IssueActivity.objects.filter(issue_id=issue_id, field="comment", verb="created").count() == 1
        assert IssueActivity.objects.filter(issue_id=issue_id, field="issue", verb="deleted").count() == 1

    @pytest.mark.django_db(transaction=True)
    def test_webhook_replay_binds_to_immutable_workspace_id_across_slug_reuse(
        self, api_key_client, workspace, project_with_states, create_user
    ):
        project, _, _ = project_with_states
        original_slug = workspace.slug

        original_webhook = Webhook.objects.create(
            workspace=workspace,
            url="https://hooks.original.example/plane",
            is_active=True,
            issue=True,
            created_by=create_user,
        )

        with (
            mock.patch("plane.bgtasks.outbox_task.run_outbox_task.delay", new=lambda *a, **k: None),
            mock.patch(
                "plane.bgtasks.outbox_task.run_outbox_task.apply_async",
                side_effect=ConnectionError("RabbitMQ unreachable"),
            ),
        ):
            response = api_key_client.post(
                self._issues_url(original_slug, project.id),
                {"name": "Confidential Workspace A Issue"},
                format="json",
            )
            assert response.status_code == status.HTTP_201_CREATED

        # Before replay: rename original workspace slug and let a successor workspace claim the old slug.
        workspace.slug = f"{original_slug}-renamed"
        workspace.save(update_fields=["slug"])

        other_owner = User.objects.create(
            email="other-owner@plane.so",
            username="other-owner",
            first_name="Other",
            last_name="Owner",
        )
        successor_ws = Workspace.objects.create(
            name="Successor Workspace",
            owner=other_owner,
            slug=original_slug,
        )
        WorkspaceMember.objects.create(workspace=successor_ws, member=other_owner, role=20)
        successor_webhook = Webhook.objects.create(
            workspace=successor_ws,
            url="https://hooks.successor.example/plane",
            is_active=True,
            issue=True,
            created_by=other_owner,
        )

        _, mock_webhook_send_async = _drain_outbox_in_process()

        assert TaskOutbox.objects.count() == 0
        assert mock_webhook_send_async.call_count == 1
        delivered_kwargs = mock_webhook_send_async.call_args.kwargs["kwargs"]
        assert delivered_kwargs["webhook_id"] == str(original_webhook.id)
        assert delivered_kwargs["webhook_id"] != str(successor_webhook.id)
        assert delivered_kwargs["workspace_id"] == str(workspace.id)

    @pytest.mark.django_db(transaction=True)
    def test_rollback_discards_inserted_outbox_entries_without_publishing(
        self, api_key_client, workspace, project_with_states
    ):
        project, _, _ = project_with_states
        url = self._issues_url(workspace.slug, project.id)
        call_count = 0
        inserted_outbox_ids = []

        def enqueue_first_then_fail(task, *args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                entry = real_enqueue_outbox_task(task, *args, **kwargs)
                inserted_outbox_ids.append(entry.id)
                return entry
            raise RuntimeError("forced failure after first TaskOutbox insert")

        with (
            mock.patch("plane.bgtasks.outbox_task.run_outbox_task.delay", new=lambda *a, **k: None),
            mock.patch("plane.bgtasks.outbox_task.run_outbox_task.apply_async") as mock_apply_async,
            mock.patch("plane.api.views.issue.enqueue_outbox_task", side_effect=enqueue_first_then_fail),
        ):
            response = api_key_client.post(url, {"name": "Should Roll Back"}, format="json")

        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert len(inserted_outbox_ids) == 1
        assert not Issue.objects.filter(name="Should Roll Back").exists()
        assert TaskOutbox.objects.count() == 0
        mock_apply_async.assert_not_called()
