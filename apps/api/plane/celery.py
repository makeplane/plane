# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import os
import sys
import logging
from datetime import timedelta

# Third party imports
from celery import Celery
from pythonjsonlogger.json import JsonFormatter
from celery.signals import (
    after_setup_logger,
    after_setup_task_logger,
    worker_init,
    worker_process_init,
    worker_process_shutdown,
    worker_ready,
)
from celery.concurrency import get_implementation
from celery.schedules import crontab, schedule

# Module imports
from plane.settings.redis import redis_instance

# Set the default Django settings module for the 'celery' program.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "plane.settings.production")

# Bootstrap OpenTelemetry before Celery wires up so CeleryInstrumentor can
# patch task execution. No-op unless OTel is active.
from plane.observability.setup import (  # noqa: E402
    configure_otel,
    flush_otel,
    init_process_providers,
)
from plane.observability.logging import TraceContextFilter, is_log_export_active, is_otel_active  # noqa: E402


# Celery worker processes defer exporter creation until the pool is known; every
# other process (wsgi/asgi/manage.py/beat) builds its providers right here.
# The OTLP gRPC exporter opens its channel eagerly and registers no
# os.register_at_fork handler, so a channel made in the prefork MainProcess and
# inherited by a forked child is not safe to export on.
configure_otel(defer_providers="worker" in sys.argv)

# Whether to trace-correlate worker logs. Same is_otel_active() gate as the
# Django LOGGING config, so the log schema only changes when traces are exported.
_OTEL_LOG_ENABLED = is_otel_active()


@worker_init.connect
def init_otel_for_non_forking_pool(sender=None, **kwargs):
    """Create the exporters in this process unless the pool is prefork.

    Fires in the worker MainProcess once Celery has resolved the pool from
    -P/--pool, the CELERY_WORKER_POOL env var or the worker_pool setting, and
    before any child is forked. threads/solo/gevent/eventlet run tasks here and
    never dispatch worker_process_init, so they need their providers now.
    """
    if get_implementation(sender.pool_cls) is not get_implementation("prefork"):
        init_process_providers()


@worker_process_init.connect
def init_otel_in_worker_child(*args, **kwargs):
    """Create this child's OTLP exporters after the prefork fork.

    No-op unless configure_otel() deferred them (Celery worker processes).
    """
    init_process_providers()


# Base JSON log fmt (unchanged off-path); the OTel variant appends the
# trace-context fields that TraceContextFilter populates.
_CELERY_LOG_FMT = '"%(levelname)s %(asctime)s %(module)s %(name)s %(message)s'
_CELERY_OTEL_LOG_FMT = (
    '"%(levelname)s %(asctime)s %(module)s %(name)s %(message)s '
    "%(service_name)s %(trace_id)s %(span_id)s %(trace_flags)s"
)


@worker_process_shutdown.connect
def flush_otel_on_worker_shutdown(*args, **kwargs):
    """Flush buffered spans/metrics when a prefork child exits.

    Prefork children exit via os._exit and skip atexit, so without this the tail
    of each child's telemetry is dropped on --max-tasks-per-child recycling and
    warm shutdown. No-op (bounded, never raises) unless OTel was configured.
    """
    flush_otel()


def _build_celery_log_handler() -> logging.Handler:
    """Build the worker's JSON StreamHandler.

    Off-path: identical to the historical handler (same fmt). When OTel logging
    is enabled, use the extended fmt and attach TraceContextFilter so worker
    log lines carry trace_id/span_id/service_name, matching the Django request
    path.
    """
    fmt = _CELERY_OTEL_LOG_FMT if _OTEL_LOG_ENABLED else _CELERY_LOG_FMT
    handler = logging.StreamHandler()
    handler.setFormatter(fmt=JsonFormatter(fmt))
    if _OTEL_LOG_ENABLED:
        handler.addFilter(TraceContextFilter())
    return handler


def _export_logs(logger: logging.Logger) -> None:
    """Also send `logger` to the collector. No-op unless OTel log export is active.

    shortcut: in the prefork MainProcess, which has no exporter (see
    configure_otel above), records only reach stdout; a lost worker is one.
    """
    if is_log_export_active():
        from opentelemetry.instrumentation.logging.handler import LoggingHandler

        logger.addHandler(LoggingHandler(level=logging.INFO))


ri = redis_instance()


# Configurable metrics push interval (in minutes)
# Default: 360 (6 hours), set to 5 for development/testing
def _get_metrics_push_interval_minutes() -> int:
    raw = os.environ.get("METRICS_PUSH_INTERVAL_MINUTES", "360")
    try:
        value = int(raw)
        # Cap at 10,000,000 minutes to prevent timedelta(minutes=...) OverflowError
        # on arbitrarily large inputs while still allowing multi-year intervals.
        return value if 0 < value <= 10_000_000 else 360
    except (ValueError, OverflowError):
        return 360


METRICS_PUSH_INTERVAL_MINUTES = _get_metrics_push_interval_minutes()

app = Celery("plane")

# Using a string here means the worker will not have to
# pickle the object when using Windows.
app.config_from_object("django.conf:settings", namespace="CELERY")

app.conf.beat_schedule = {
    # Intra day recurring jobs
    "flush-task-outbox": {
        "task": "plane.bgtasks.outbox_task.flush_task_outbox",
        "schedule": schedule(run_every=timedelta(seconds=10)),
    },
    "check-every-five-minutes-to-send-email-notifications": {
        "task": "plane.bgtasks.email_notification_task.stack_email_notification",
        "schedule": crontab(minute="*/5"),  # Every 5 minutes
    },
    "check-every-five-minutes-to-unsnooze-intake-issues": {
        "task": "plane.bgtasks.issue_automation_task.unsnooze_expired_intake_issues",
        "schedule": crontab(minute="*/5"),  # Every 5 minutes
    },
    "push-instance-metrics": {
        "task": "plane.license.bgtasks.telemetry_metrics.push_instance_metrics",
        "schedule": schedule(run_every=timedelta(minutes=METRICS_PUSH_INTERVAL_MINUTES)),
    },
    # Occurs once every day
    "check-every-day-to-delete-hard-delete": {
        "task": "plane.bgtasks.deletion_task.hard_delete",
        "schedule": crontab(hour=0, minute=0),  # UTC 00:00
    },
    "check-every-day-to-archive-and-close": {
        "task": "plane.bgtasks.issue_automation_task.archive_and_close_old_issues",
        "schedule": crontab(hour=1, minute=0),  # UTC 01:00
    },
    "check-every-day-to-delete_exporter_history": {
        "task": "plane.bgtasks.exporter_expired_task.delete_old_s3_link",
        "schedule": crontab(hour=1, minute=30),  # UTC 01:30
    },
    "check-every-day-to-delete-file-asset": {
        "task": "plane.bgtasks.file_asset_task.delete_unuploaded_file_asset",
        "schedule": crontab(hour=2, minute=0),  # UTC 02:00
    },
    "check-every-day-to-delete-api-logs": {
        "task": "plane.bgtasks.cleanup_task.delete_api_logs",
        "schedule": crontab(hour=2, minute=30),  # UTC 02:30
    },
    "check-every-day-to-delete-email-notification-logs": {
        "task": "plane.bgtasks.cleanup_task.delete_email_notification_logs",
        "schedule": crontab(hour=2, minute=45),  # UTC 02:45
    },
    "check-every-day-to-delete-page-versions": {
        "task": "plane.bgtasks.cleanup_task.delete_page_versions",
        "schedule": crontab(hour=3, minute=0),  # UTC 03:00
    },
    "check-every-day-to-delete-issue-description-versions": {
        "task": "plane.bgtasks.cleanup_task.delete_issue_description_versions",
        "schedule": crontab(hour=3, minute=15),  # UTC 03:15
    },
    "check-every-day-to-delete-webhook-logs": {
        "task": "plane.bgtasks.cleanup_task.delete_webhook_logs",
        "schedule": crontab(hour=3, minute=30),  # UTC 03:30
    },
    "check-every-day-to-delete-exporter-history": {
        "task": "plane.bgtasks.exporter_expired_task.delete_old_s3_link",
        "schedule": crontab(hour=3, minute=45),  # UTC 03:45
    },
}


# Setup logging
@after_setup_logger.connect
def setup_loggers(logger, *args, **kwargs):
    logger.addHandler(_build_celery_log_handler())
    # Not `logger`, the root: it also gets third-party lines, such as httpx's raw request URLs.
    _export_logs(logging.getLogger("celery"))
    if is_log_export_active():
        # Django's dictConfig disabled it, which hides the error of every task that crashes.
        logging.getLogger("celery.app.trace").disabled = False


@after_setup_task_logger.connect
def setup_task_loggers(logger, *args, **kwargs):
    logger.addHandler(_build_celery_log_handler())
    _export_logs(logger)


# Load task modules from all registered Django app configs.
app.autodiscover_tasks()


@worker_ready.connect
def flush_outbox_on_worker_ready(**kwargs):
    try:
        from plane.bgtasks.outbox_task import flush_task_outbox

        flush_task_outbox.apply_async(retry=False)
    except Exception:
        pass


app.conf.beat_scheduler = "django_celery_beat.schedulers.DatabaseScheduler"
