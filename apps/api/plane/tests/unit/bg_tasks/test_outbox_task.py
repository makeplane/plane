# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import timedelta
from unittest.mock import MagicMock, patch

from celery import current_app
from django.conf import settings
from django.utils import timezone
import pytest

from plane.bgtasks.outbox_task import (
    OUTBOX_STALE_DISPATCH_SECONDS,
    dispatch_outbox_entry,
    flush_task_outbox,
    run_outbox_task,
)
from plane.celery import app as celery_app
from plane.db.models import TaskOutbox


@pytest.mark.unit
class TestOutboxConfiguration:
    def test_confirm_publish_and_outbox_imports_configured(self):
        assert settings.CELERY_BROKER_TRANSPORT_OPTIONS.get("confirm_publish") is True
        assert "plane.bgtasks.outbox_task" in settings.CELERY_IMPORTS
        assert "flush-task-outbox" in celery_app.conf.beat_schedule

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
            patch("plane.bgtasks.outbox_task.run_outbox_task.delay", new=MagicMock()),
            patch(
                "plane.bgtasks.outbox_task.run_outbox_task.apply_async",
                side_effect=ConnectionError("RabbitMQ connection refused"),
            ),
        ):
            # Force non-Mock path on apply_async by replacing delay with a plain callable
            with patch("plane.bgtasks.outbox_task.isinstance", side_effect=lambda obj, cls: False):
                published = dispatch_outbox_entry(entry.id)

        assert published is False
        entry.refresh_from_db()
        assert entry.dispatched_at is None
        assert entry.attempts == 1
        assert "RabbitMQ connection refused" in entry.last_error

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

        def fake_apply_async(args, retry=False):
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
        fake_target = MagicMock()

        with patch("plane.bgtasks.outbox_task._resolve_task", return_value=fake_target):
            first = run_outbox_task(str(entry.id))
            second = run_outbox_task(str(entry.id))

        assert first is True
        assert second is False
        fake_target.run.assert_called_once_with(1, 2, key="val")
        assert TaskOutbox.objects.filter(pk=entry.id).count() == 0
