# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import timedelta
import json
from unittest.mock import MagicMock, patch

from celery import current_app
from django.conf import settings
from django.utils import timezone
import pytest

from plane.bgtasks.outbox_task import (
    OUTBOX_LEASE_SECONDS,
    OUTBOX_STALE_DISPATCH_SECONDS,
    dispatch_outbox_entry,
    flush_task_outbox,
    run_outbox_task,
)
from plane.bgtasks.work_item_link_task import CRAWL_TIME_LIMIT_SECONDS, crawl_work_item_link_title
from plane.celery import app as celery_app
from plane.db.models import Issue, IssueActivity, IssueLink, Project, TaskOutbox


@pytest.mark.unit
class TestOutboxConfiguration:
    def test_confirm_publish_and_outbox_imports_configured(self):
        assert settings.CELERY_BROKER_TRANSPORT_OPTIONS.get("confirm_publish") is True
        assert "plane.bgtasks.outbox_task" in settings.CELERY_IMPORTS
        assert "plane.bgtasks.notification_task" in settings.CELERY_IMPORTS
        assert "flush-task-outbox" in celery_app.conf.beat_schedule
        assert run_outbox_task.time_limit == OUTBOX_LEASE_SECONDS

        current_app.loader.import_default_modules()
        assert "plane.bgtasks.outbox_task.run_outbox_task" in current_app.tasks
        assert "plane.bgtasks.outbox_task.flush_task_outbox" in current_app.tasks


@pytest.mark.unit
@pytest.mark.django_db
class TestOutboxLifecycle:
    def test_dispatch_leaves_entry_pending_when_broker_raises(self):
        entry = TaskOutbox.objects.create(
            task_name="plane.bgtasks.issue_activities_task.issue_activity",
            task_args=[],
            task_kwargs={"type": "issue.activity.created"},
        )

        with (
            patch("plane.bgtasks.outbox_task.run_outbox_task.delay", new=lambda *a, **k: None),
            patch(
                "plane.bgtasks.outbox_task.run_outbox_task.apply_async",
                side_effect=ConnectionError("RabbitMQ connection refused"),
            ),
        ):
            published = dispatch_outbox_entry(entry.id)

        assert published is False
        entry.refresh_from_db()
        assert entry.dispatched_at is None
        assert entry.attempts == 1
        assert "RabbitMQ connection refused" in entry.last_error

    def test_dispatch_propagates_target_task_hard_time_limit(self):
        entry = TaskOutbox.objects.create(
            task_name="plane.bgtasks.work_item_link_task.crawl_work_item_link_title",
            task_args=["00000000-0000-0000-0000-000000000001", "https://plane.so"],
            task_kwargs={},
        )
        captured = {}

        def fake_apply_async(args, **options):
            captured["args"] = args
            captured["options"] = options

        with (
            patch("plane.bgtasks.outbox_task.run_outbox_task.delay", new=lambda *a, **k: None),
            patch("plane.bgtasks.outbox_task.run_outbox_task.apply_async", side_effect=fake_apply_async),
        ):
            published = dispatch_outbox_entry(entry.id)

        assert published is True
        assert captured["args"] == [str(entry.id)]
        assert captured["options"]["retry"] is False
        assert captured["options"]["time_limit"] == CRAWL_TIME_LIMIT_SECONDS

    def test_flush_replays_pending_and_stale_dispatched_entries(self):
        pending = TaskOutbox.objects.create(
            task_name="plane.bgtasks.issue_activities_task.issue_activity",
            task_kwargs={"type": "issue.activity.created"},
        )
        stale = TaskOutbox.objects.create(
            task_name="plane.bgtasks.webhook_task.model_activity",
            task_kwargs={"model_name": "issue"},
            dispatched_at=timezone.now() - timedelta(seconds=OUTBOX_STALE_DISPATCH_SECONDS + 10),
        )
        fresh = TaskOutbox.objects.create(
            task_name="plane.bgtasks.webhook_task.model_activity",
            task_kwargs={"model_name": "issue"},
            dispatched_at=timezone.now(),
        )

        dispatched_ids = []

        def fake_apply_async(args, **options):
            dispatched_ids.append(args[0])

        with (
            patch("plane.bgtasks.outbox_task.run_outbox_task.delay", new=lambda *a, **k: None),
            patch("plane.bgtasks.outbox_task.run_outbox_task.apply_async", side_effect=fake_apply_async),
        ):
            count = flush_task_outbox()

        assert count == 2
        assert dispatched_ids == [str(pending.id), str(stale.id)]
        pending.refresh_from_db()
        stale.refresh_from_db()
        fresh.refresh_from_db()
        assert pending.dispatched_at is not None
        assert stale.dispatched_at > timezone.now() - timedelta(seconds=5)

    def test_run_outbox_task_executes_once_and_hard_deletes_entry(self):
        entry = TaskOutbox.objects.create(
            task_name="plane.bgtasks.issue_activities_task.issue_activity",
            task_args=[1, 2],
            task_kwargs={"key": "val"},
        )
        fake_target = MagicMock(spec=["run"])

        with patch("plane.bgtasks.outbox_task._resolve_task", return_value=fake_target):
            first = run_outbox_task(str(entry.id))
            second = run_outbox_task(str(entry.id))

        assert first is True
        assert second is False
        fake_target.run.assert_called_once_with(1, 2, key="val")
        assert TaskOutbox.objects.filter(pk=entry.id).count() == 0

    def test_stale_worker_cannot_delete_or_unlock_newer_lease(self):
        entry = TaskOutbox.objects.create(
            task_name="plane.bgtasks.deletion_task.soft_delete_related_objects",
            task_args=["db", "issue", "00000000-0000-0000-0000-000000000001"],
            task_kwargs={},
        )
        newer_lease = timezone.now() + timedelta(seconds=OUTBOX_LEASE_SECONDS + 300)

        def slow_success(*args, **kwargs):
            # Simulate another worker taking over with a newer lease while Worker 1 ran.
            TaskOutbox.objects.filter(pk=entry.id).update(locked_until=newer_lease)

        fake_target = MagicMock(spec=["run"])
        fake_target.run.side_effect = slow_success

        with patch("plane.bgtasks.outbox_task._resolve_task", return_value=fake_target):
            completed = run_outbox_task(str(entry.id))

        assert completed is False
        entry.refresh_from_db()
        assert entry.locked_until == newer_lease

        # Also verify a stale worker raising an exception does not clear the newer lease.
        TaskOutbox.objects.filter(pk=entry.id).update(locked_until=None)

        def slow_failure(*args, **kwargs):
            TaskOutbox.objects.filter(pk=entry.id).update(locked_until=newer_lease)
            raise RuntimeError("stale worker failure")

        fake_failing_target = MagicMock(spec=["run"])
        fake_failing_target.run.side_effect = slow_failure

        with patch("plane.bgtasks.outbox_task._resolve_task", return_value=fake_failing_target):
            with pytest.raises(RuntimeError, match="stale worker failure"):
                run_outbox_task(str(entry.id))

        entry.refresh_from_db()
        assert entry.locked_until == newer_lease

    def test_issue_activity_internal_failure_propagates_and_retains_entry(self, workspace, create_user):
        project = Project.objects.create(
            name="Retry Project",
            identifier="RTP",
            workspace=workspace,
            created_by=create_user,
        )
        issue = Issue.objects.create(
            name="Retry Issue",
            project=project,
            workspace=workspace,
            created_by=create_user,
        )
        entry = TaskOutbox.objects.create(
            task_name="plane.bgtasks.issue_activities_task.issue_activity",
            task_kwargs={
                "type": "issue.activity.created",
                "requested_data": json.dumps({"name": "Retry Issue"}),
                "actor_id": str(create_user.id),
                "issue_id": str(issue.id),
                "project_id": str(project.id),
                "current_instance": None,
                "epoch": int(timezone.now().timestamp()),
                "notification": True,
                "origin": "http://localhost:3000",
            },
        )

        # Redis raises before activity creation: entry must NOT be silently deleted.
        failing_redis = MagicMock()
        failing_redis.set.side_effect = ConnectionError("Redis unavailable")
        with patch("plane.bgtasks.issue_activities_task.redis_instance", return_value=failing_redis):
            with pytest.raises(ConnectionError, match="Redis unavailable"):
                run_outbox_task(str(entry.id))

        entry.refresh_from_db()
        assert entry.locked_until is None
        assert entry.dispatched_at is None
        assert "Redis unavailable" in entry.last_error
        assert IssueActivity.objects.filter(issue=issue).count() == 0

    def test_crawl_link_does_not_overwrite_newer_url_metadata(self, workspace, create_user):
        project = Project.objects.create(
            name="Link Project",
            identifier="LNK",
            workspace=workspace,
            created_by=create_user,
        )
        issue = Issue.objects.create(
            name="Link Issue",
            project=project,
            workspace=workspace,
            created_by=create_user,
        )
        link = IssueLink.objects.create(
            title="Docs",
            url="https://new.example.com",
            metadata={"title": "New Title"},
            issue=issue,
            project=project,
            workspace=workspace,
            created_by=create_user,
        )

        with patch(
            "plane.bgtasks.work_item_link_task.crawl_work_item_link_title_and_favicon",
            return_value={"title": "Stale Old Title"},
        ):
            crawl_work_item_link_title(str(link.id), "https://old.example.com")

        link.refresh_from_db()
        assert link.metadata == {"title": "New Title"}
