# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""When a rule runs, and the record of each time it did."""

# Django imports
from django.db import IntegrityError, transaction

# Module imports
from plane.billing.services.entitlements import (
    WORKFLOW_ENGINE_FLAG_CODE,
    WORKSPACE_STATE_LOCKED,
    feature_gate_rejection,
    workspace_access_state,
)
from plane.db.models import Issue, WorkflowRule, WorkflowRuleOptOut, WorkflowRun
from plane.utils.exception_logger import log_exception

from . import actions
from .catalog import ACTION_COMPLETE_DUPLICATE, CONDITION_PRIORITY, CONDITION_SINGLE_DUPLICATE, TRIGGER_STATE_CHANGED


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


def run_state_changed(issue_id, epoch: int) -> int:
    """Run the rules waiting for the state this work item just entered. Returns how many ran."""
    issue = _issues().filter(pk=issue_id).first()
    if issue is None or issue.state is None:
        return 0
    started = 0
    for rule in WorkflowRule.objects.filter(is_enabled=True, trigger=TRIGGER_STATE_CHANGED):
        if rule.trigger_config.get("state_group") != issue.state.group:
            continue
        started += _attempt(rule, issue, f"{issue.state_id}:{epoch}")
    return started
