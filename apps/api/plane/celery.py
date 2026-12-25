# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import os
import logging

# Third party imports
from celery import Celery
from pythonjsonlogger.json import JsonFormatter
from celery.signals import after_setup_logger, after_setup_task_logger, task_postrun, task_prerun
from celery.schedules import crontab

# Module imports
from plane.settings.redis import redis_instance

# Set the default Django settings module for the 'celery' program.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "plane.settings.production")

ri = redis_instance()


app = Celery("plane")

# Using a string here means the worker will not have to
# pickle the object when using Windows.
app.config_from_object("django.conf:settings", namespace="CELERY")

app.conf.beat_schedule = {
    # Intra day recurring jobs
    "check-every-five-minutes-to-send-email-notifications": {
        "task": "plane.bgtasks.email_notification_task.stack_email_notification",
        "schedule": crontab(minute="*/5"),  # Every 5 minutes
    },
    "check-every-five-minutes-to-unsnooze-intake-issues": {
        "task": "plane.bgtasks.issue_automation_task.unsnooze_expired_intake_issues",
        "schedule": crontab(minute="*/5"),  # Every 5 minutes
    },
    "check-every-minute-to-send-notification-channel-notifications": {
        "task": "plane.bgtasks.notification_channel_task.stack_notification_channel",
        "schedule": crontab(minute="*"),  # Every minute
    },
    # Re-verify payments a gateway left processing or unavailable. Runs from beat
    # so retries still happen when the broker is down at callback time.
    "retry-pending-payment-verifications": {
        "task": "plane.billing.services.tasks.retry_pending_verifications",
        "schedule": crontab(minute="*"),  # Every minute
    },
    # Re-query stale / abandoned transactions left in pending or redirected status.
    "requery-stale-payment-transactions": {
        "task": "plane.billing.services.tasks.requery_stale_transactions",
        "schedule": crontab(minute="*/5"),  # Every 5 minutes
    },
    # Money an ambiguous payment parked in a workspace's hold goes back to the
    # wallet after ninety days if no operator decided on it, so it is never lost.
    "release-expired-payment-holds": {
        "task": "plane.billing.services.tasks.release_expired_holds",
        "schedule": crontab(hour=1, minute=0),  # UTC 01:00, daily
    },
    # Renewal reminders for workspace admins. Daily, after the hold release, and
    # only the day's mark is looked at, so a missed run is not made up later.
    "send-renewal-notices": {
        "task": "plane.billing.services.tasks.send_renewal_notices",
        "schedule": crontab(hour=2, minute=0),  # UTC 02:00, daily
    },
    # Workflow rules about late work items. Hourly; each rule acts once per item and due date.
    "run-overdue-workflow-rules": {
        "task": "plane.bgtasks.workflow_rule_task.run_overdue_rules",
        "schedule": crontab(minute=15),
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
    "check-every-hour-to-delete-ai-jobs": {
        "task": "plane.bgtasks.cleanup_task.delete_ai_jobs",
        "schedule": crontab(minute=20),
    },
    "check-every-day-to-delete-domain-events": {
        "task": "plane.bgtasks.cleanup_task.delete_domain_events",
        "schedule": crontab(hour=3, minute=50),  # UTC 03:50
    },
    "check-every-day-to-delete-exporter-history": {
        "task": "plane.bgtasks.exporter_expired_task.delete_old_s3_link",
        "schedule": crontab(hour=3, minute=45),  # UTC 03:45
    },
}


# Domain events written while a task runs say they came from a task
_task_event_contexts = {}


@task_prerun.connect
def enter_task_event_context(task_id=None, **kwargs):
    from plane.events.context import event_context

    context = event_context(origin="task")
    context.__enter__()
    _task_event_contexts[task_id] = context


@task_postrun.connect
def exit_task_event_context(task_id=None, **kwargs):
    context = _task_event_contexts.pop(task_id, None)
    if context is not None:
        context.__exit__(None, None, None)


# Setup logging
@after_setup_logger.connect
def setup_loggers(logger, *args, **kwargs):
    formatter = JsonFormatter('"%(levelname)s %(asctime)s %(module)s %(name)s %(message)s')
    handler = logging.StreamHandler()
    handler.setFormatter(fmt=formatter)
    logger.addHandler(handler)


@after_setup_task_logger.connect
def setup_task_loggers(logger, *args, **kwargs):
    formatter = JsonFormatter('"%(levelname)s %(asctime)s %(module)s %(name)s %(message)s')
    handler = logging.StreamHandler()
    handler.setFormatter(fmt=formatter)
    logger.addHandler(handler)


# Load task modules from all registered Django app configs.
app.autodiscover_tasks()

app.conf.beat_scheduler = "django_celery_beat.schedulers.DatabaseScheduler"
