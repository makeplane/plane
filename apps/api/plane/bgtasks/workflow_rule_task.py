# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Celery entry points of the workflow engine."""

# Third party imports
from celery import shared_task

# Module imports
from plane.utils.workflow_rules import engine


@shared_task
def run_state_changed_rules(issue_id, epoch):
    return engine.run_state_changed(issue_id, epoch)


@shared_task
def run_rules_for_event(event_id):
    """Sent by the event hub for a work item whose state changed."""
    return engine.run_event(event_id)


@shared_task
def run_overdue_rules():
    return engine.run_overdue()
