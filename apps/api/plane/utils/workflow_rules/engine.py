# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""When a rule runs, and the record of each time it did."""

# Python imports
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

# Django imports
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

# Module imports
from plane.billing.services.entitlements import (
    WORKFLOW_ENGINE_FLAG_CODE,
    WORKSPACE_STATE_LOCKED,
    feature_gate_rejection,
    workspace_access_state,
)
from plane.db.models import DomainEvent, Issue, WorkflowRule, WorkflowRuleOptOut, WorkflowRun
from plane.events.context import event_context
from plane.utils.exception_logger import log_exception

from . import actions
from .catalog import (
    ACTION_COMPLETE_DUPLICATE,
    CONDITION_PRIORITY,
    CONDITION_SINGLE_DUPLICATE,
    TRIGGER_OVERDUE,
    TRIGGER_STATE_CHANGED,
)

# an older event is left alone: the path in use then has dealt with it, or nobody is waiting any more
MAX_EVENT_AGE = timedelta(hours=24)

# a work item in one of these can still be late
OPEN_GROUPS = ("backlog", "unstarted", "started")


def _issues():
    # drafts, triage, archived and removed work items are not automated
    return Issue.issue_objects.select_related("state", "project", "workspace")


def applies_to(rule, workspace) -> bool:
    if workspace_access_state(workspace) == WORKSPACE_STATE_LOCKED:
        return False
    if feature_gate_rejection(workspace, WORKFLOW_ENGINE_FLAG_CODE) is not None:
        return False
    return not WorkflowRuleOptOut.objects.filter(rule=rule, workspace=workspace).exists()


def conditions_met(rule, issue) -> bool:
    for condition in rule.conditions:
        if condition["type"] == CONDITION_PRIORITY and issue.priority not in condition["config"]["priorities"]:
            return False
    needs_partner = any(block["type"] == CONDITION_SINGLE_DUPLICATE for block in rule.conditions) or any(
        action["type"] == ACTION_COMPLETE_DUPLICATE for action in rule.actions
    )
    return not needs_partner or actions.single_duplicate_partner(issue) is not None


def run_rule(rule, issue, dedupe_key: str):
    """Run the rule on the work item once. None when it does not apply or already ran."""
    if not applies_to(rule, issue.workspace) or not conditions_met(rule, issue):
        return None
    try:
        with transaction.atomic():
            run = WorkflowRun.objects.create(
                rule=rule, workspace=issue.workspace, project=issue.project, issue=issue, dedupe_key=dedupe_key
            )
    except IntegrityError:
        return None

    done, skipped = [], []
    try:
        with event_context(origin="automation", actor_type="AUTOMATION", chain_depth=1):
            for action in rule.actions:
                try:
                    done.append(actions.execute(action, rule, issue))
                except actions.Skip as reason:
                    skipped.append(str(reason))
    except Exception as error:
        log_exception(error)
        run.status, run.detail = WorkflowRun.STATUS_FAILED, str(error)[:500]
    else:
        run.status = WorkflowRun.STATUS_SUCCESS if done else WorkflowRun.STATUS_SKIPPED
        run.detail = "؛ ".join(done + skipped)
    run.save(update_fields=["status", "detail", "updated_at"])
    return run


def _attempt(rule, issue, dedupe_key: str) -> bool:
    """One rule that breaks must not stop the others."""
    try:
        return run_rule(rule, issue, dedupe_key) is not None
    except Exception as error:
        log_exception(error)
        return False


def run_state_changed(issue_id, occasion: int) -> int:
    """Run the rules waiting for the state this work item just entered. Returns how many ran."""
    issue = _issues().filter(pk=issue_id).first()
    if issue is None or issue.state is None:
        return 0
    started = 0
    for rule in WorkflowRule.objects.filter(is_enabled=True, trigger=TRIGGER_STATE_CHANGED):
        if rule.trigger_config.get("state_group") != issue.state.group:
            continue
        started += _attempt(rule, issue, f"{issue.state_id}:{occasion}")
    return started


def run_event(event_id) -> int:
    """Run the state-change rules for one event of the outbox. Returns how many ran."""
    if settings.WORKFLOW_EVENT_SOURCE != "hub":
        return 0
    event = DomainEvent.objects.filter(
        event_id=event_id,
        type="work_item.updated",
        changed_fields__contains=["state_id"],
        occurred_at__gte=timezone.now() - MAX_EVENT_AGE,
    ).first()
    # what the engine changed itself starts no further rule
    if event is None or event.origin == "automation":
        return 0
    return run_state_changed(event.entity_id, event.id)


def deadline(issue) -> datetime:
    """A due date is a day: it is missed when that day ends in the project's timezone."""
    zone = ZoneInfo(issue.project.timezone or "UTC")
    return datetime.combine(issue.target_date + timedelta(days=1), time.min, tzinfo=zone)


def _run_overdue_rule(rule, now) -> int:
    after = timedelta(hours=rule.trigger_config["from_hours"])
    to_hours = rule.trigger_config.get("to_hours")
    until = timedelta(hours=to_hours) if to_hours else None

    # A rough window on the date, a day or two wider than needed for any timezone. The lower
    # bound keeps the hourly run from reading every old work item again.
    earliest = (rule.enabled_at - after).date()
    if until is not None:
        earliest = max(earliest, (now - until).date())
    issues = _issues().filter(
        state__group__in=OPEN_GROUPS,
        target_date__gte=earliest - timedelta(days=2),
        target_date__lte=(now - after).date() + timedelta(days=1),
    )
    already = set(WorkflowRun.objects.filter(rule=rule, issue__in=issues).values_list("issue_id", "dedupe_key"))

    started = 0
    for issue in issues.iterator(chunk_size=500):
        missed = deadline(issue)
        mark = missed + after
        # switching a rule on does not reach back to marks that had already passed
        if now < mark or mark < rule.enabled_at or (until is not None and now >= missed + until):
            continue
        key = issue.target_date.isoformat()
        if (issue.pk, key) not in already:
            started += _attempt(rule, issue, key)
    return started


def run_overdue(now: datetime | None = None) -> int:
    """Run the rules about late work. Returns how many ran."""
    now = now or timezone.now()
    started = 0
    for rule in WorkflowRule.objects.filter(is_enabled=True, trigger=TRIGGER_OVERDUE, enabled_at__isnull=False):
        try:
            started += _run_overdue_rule(rule, now)
        except Exception as error:
            log_exception(error)
    return started
