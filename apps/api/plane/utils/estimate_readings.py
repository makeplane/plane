# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The estimate and the spend of work items, as the accuracy reports read them."""

# Python imports
from decimal import Decimal, InvalidOperation

# Module imports
from plane.billing.services.entitlements import estimate_rollup_enabled
from plane.db.models import Issue, IssueEstimateValue, IssueSpendValue
from plane.db.models.estimate import EstimateType
from plane.utils.estimate_accuracy import Reading
from plane.utils.estimate_rollup import SUMMED_TYPES
from plane.utils.logged_time import logged_time_amounts_by_issue
from plane.utils.member_rates import auto_cost_spend


def _number(text):
    try:
        return Decimal(text or "")
    except InvalidOperation:
        return None


def _amount_reading(amount):
    """A worked out amount, written without trailing zeros."""
    return Reading(label=format(amount.normalize(), "f"), amount=amount, key=None)


def _point_reading(value, key):
    return Reading(label=value, amount=_number(value), key=key)


def estimate_readings(project, estimate, issue_ids) -> dict:
    """The estimate of each work item: the primary attribute is kept on the work item itself."""
    if estimate.id == project.estimate_id:
        # not issue_objects: an archived work item keeps its estimate
        rows = Issue.objects.filter(pk__in=issue_ids, estimate_point__estimate_id=estimate.id).values_list(
            "id", "estimate_point__value", "estimate_point__key"
        )
    else:
        rows = IssueEstimateValue.objects.filter(issue_id__in=issue_ids, estimate=estimate).values_list(
            "issue_id", "estimate_point__value", "estimate_point__key"
        )
    return {issue_id: _point_reading(value, key) for issue_id, value, key in rows}


def spend_readings(project, estimate, issue_ids) -> dict:
    """The spend of each work item, from the same sources as the spend shown on the work item."""
    if estimate.type == EstimateType.TIME:
        amounts = logged_time_amounts_by_issue(estimate, issue_ids)
        return {issue_id: _amount_reading(amount) for issue_id, amount in amounts.items()}
    if estimate.type == EstimateType.COST:
        # a partly priced cost is only a part of what was spent, so it cannot be compared
        return {
            issue_id: _amount_reading(total["amount"])
            for issue_id, total in auto_cost_spend(estimate, project.workspace, issue_ids).items()
            if total["amount"] is not None and not total["uncovered_seconds"]
        }
    rows = IssueSpendValue.objects.filter(issue_id__in=issue_ids, estimate=estimate).values_list(
        "issue_id", "amount", "estimate_point__value", "estimate_point__key"
    )
    readings = {}
    for issue_id, amount, value, key in rows:
        if value is not None:
            readings[issue_id] = _point_reading(value, key)
        elif amount is not None:
            readings[issue_id] = _amount_reading(amount)
    return readings


def rolled_up_parent_ids(project, estimate) -> set:
    """Parents whose figures come from their sub-work items, which are counted themselves."""
    if estimate.type not in SUMMED_TYPES or not estimate_rollup_enabled(project.workspace):
        return set()
    return set(
        Issue.issue_objects.filter(project_id=project.id, parent_id__isnull=False).values_list("parent_id", flat=True)
    )
