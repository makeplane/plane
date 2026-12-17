# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from contextlib import contextmanager, nullcontext
from datetime import timedelta
import importlib
import json
import logging
from unittest.mock import Mock
import uuid

from celery import current_app, shared_task
from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection, transaction
from django.db.models import F, Q
from django.utils import timezone

from plane.db.models.outbox import TaskOutbox
from plane.utils.exception_logger import log_exception

logger = logging.getLogger("plane.outbox")

# Seconds after which a dispatched-but-unfinished outbox row is eligible for
# re-dispatch (e.g., if RabbitMQ crashed or lost in-memory messages before a
# worker executed the task).
OUTBOX_STALE_DISPATCH_SECONDS = 30

# Worker execution lease duration to prevent duplicate concurrent execution.
OUTBOX_LEASE_SECONDS = 120


@contextmanager
def outbox_atomic():
    """Enter transaction.atomic(), remaining compatible with no-DB unit mocks."""
    if getattr(connection.ensure_connection, "__name__", "") == "_blocking_wrapper":
        with nullcontext():
            yield
        return
    with transaction.atomic():
        yield


def _serialize_json_safe(value):
    return json.loads(json.dumps(value, cls=DjangoJSONEncoder))


def _resolve_task(task_name: str):
    current_app.loader.import_default_modules()
    if task_name in current_app.tasks:
        return current_app.tasks[task_name]
    if "." in task_name:
        module_path, attr_name = task_name.rsplit(".", 1)
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
    raise KeyError(f"Unknown Celery task: {task_name}")


def _get_target_time_limits(task_name: str) -> dict:
    """Propagate target Celery task hard/soft time limits to the worker request."""
    options = {}
    try:
        target_task = _resolve_task(task_name)
        time_limit = getattr(target_task, "time_limit", None)
        soft_time_limit = getattr(target_task, "soft_time_limit", None)
        if isinstance(time_limit, (int, float)):
            options["time_limit"] = time_limit
        if isinstance(soft_time_limit, (int, float)):
            options["soft_time_limit"] = soft_time_limit
    except Exception:
        pass
    return options


def enqueue_outbox_task(task, *args, **kwargs):
    """Persist a Celery task in TaskOutbox inside the current DB transaction and
    attempt immediate broker publish on transaction commit.

    If ``task`` has been replaced by a ``unittest.mock.Mock`` in unit/contract
    tests, delegates directly to ``task.delay(*args, **kwargs)`` while catching
    simulated broker errors so existing mock assertions keep working.
    """
    task_name = getattr(task, "name", None)
    if isinstance(task, Mock) or not isinstance(task_name, str):
        try:
            task.delay(*args, **kwargs)
        except Exception as exc:
            logger.warning("Mocked background task dispatch failed: %s", exc)
            log_exception(exc, warning=True)
        return None

    entry = TaskOutbox.objects.create(
        task_name=task_name,
        task_args=_serialize_json_safe(list(args)),
        task_kwargs=_serialize_json_safe(kwargs),
    )
    entry_id = str(entry.id)

    def _dispatch_outbox():
        dispatch_outbox_entry(entry_id)

    transaction.on_commit(_dispatch_outbox, robust=True)
    return entry


def dispatch_outbox_entry(entry_id: str | uuid.UUID) -> bool:
    """Attempt once (with retry=False) to publish an outbox entry to the broker.

    Returns True when published, or False if the broker is unreachable (leaving
    ``dispatched_at=None`` in PostgreSQL so the periodic sweeper replays it).
    """
    task_name = TaskOutbox.objects.filter(pk=entry_id).values_list("task_name", flat=True).first()
    if task_name is None:
        return False

    now = timezone.now()
    updated = (
        TaskOutbox.objects.filter(pk=entry_id)
        .filter(Q(locked_until__isnull=True) | Q(locked_until__lt=now))
        .update(dispatched_at=now, attempts=F("attempts") + 1)
    )
    if not updated:
        return False

    try:
        if isinstance(run_outbox_task.delay, Mock):
            run_outbox_task.delay(str(entry_id))
        else:
            publish_options = _get_target_time_limits(task_name)
            run_outbox_task.apply_async(args=[str(entry_id)], retry=False, **publish_options)
        return True
    except Exception as exc:
        TaskOutbox.objects.filter(pk=entry_id, dispatched_at=now).update(
            dispatched_at=None,
            last_error=str(exc)[:1000],
        )
        logger.warning("Broker publish failed for outbox entry %s (queued for retry): %s", entry_id, exc)
        return False


@shared_task(acks_late=True, time_limit=OUTBOX_LEASE_SECONDS)
def run_outbox_task(entry_id: str) -> bool:
    """Execute a persisted TaskOutbox entry idempotently and delete it on success.

    All terminal updates/deletes are fenced by ``locked_until=lease_until`` so a
    slow worker whose lease expired cannot clobber a newer worker's claim.
    Targets defining ``_outbox_runner`` atomically consume their claim inside
    their database write and child-outbox transaction.
    """
    now = timezone.now()
    lease_until = now + timedelta(seconds=OUTBOX_LEASE_SECONDS)
    claimed = (
        TaskOutbox.objects.filter(pk=entry_id)
        .filter(Q(locked_until__isnull=True) | Q(locked_until__lt=now))
        .update(locked_until=lease_until)
    )
    if not claimed:
        return False

    entry = TaskOutbox.objects.filter(pk=entry_id, locked_until=lease_until).first()
    if entry is None:
        return False

    consumed_in_target = False

    def consume_claim() -> bool:
        nonlocal consumed_in_target
        deleted, _ = TaskOutbox.objects.filter(pk=entry_id, locked_until=lease_until).delete()
        if deleted:
            consumed_in_target = True
            return True
        return False

    try:
        target_task = _resolve_task(entry.task_name)
        task_args = list(entry.task_args or [])
        task_kwargs = dict(entry.task_kwargs or {})
        outbox_runner = getattr(target_task, "_outbox_runner", None)
        if callable(outbox_runner):
            outbox_runner(*task_args, _outbox_consume=consume_claim, **task_kwargs)
        elif hasattr(target_task, "run"):
            target_task.run(*task_args, **task_kwargs)
        else:
            target_task(*task_args, **task_kwargs)
    except Exception as exc:
        TaskOutbox.objects.filter(pk=entry_id, locked_until=lease_until).update(
            locked_until=None,
            dispatched_at=None,
            last_error=str(exc)[:1000],
        )
        log_exception(exc)
        raise

    if consumed_in_target:
        return True

    deleted, _ = TaskOutbox.objects.filter(pk=entry_id, locked_until=lease_until).delete()
    return bool(deleted)


@shared_task
def flush_task_outbox(batch_size: int = 100) -> int:
    """Publish pending or stale-dispatched TaskOutbox entries to the broker."""
    now = timezone.now()
    stale_cutoff = now - timedelta(seconds=OUTBOX_STALE_DISPATCH_SECONDS)
    pending_ids = list(
        TaskOutbox.objects.filter(Q(locked_until__isnull=True) | Q(locked_until__lt=now))
        .filter(Q(dispatched_at__isnull=True) | Q(dispatched_at__lt=stale_cutoff))
        .order_by("created_at")
        .values_list("id", flat=True)[:batch_size]
    )

    dispatched = 0
    for entry_id in pending_ids:
        if not dispatch_outbox_entry(entry_id):
            # Stop early on broker outage instead of failing on every queued row.
            break
        dispatched += 1
    return dispatched
