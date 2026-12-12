# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A work item with sub-work items has no points, time or cost of its own: it shows their sum.

Only the leaves below it count. Categories cannot be added up, so they stay a choice on every item.
"""

# Python imports
from decimal import Decimal, InvalidOperation

# Third party imports
from crum import get_current_user

# Module imports
from plane.billing.services.entitlements import estimate_rollup_enabled, estimate_spend_rejection
from plane.utils.work_item_history import record_estimate_change
from plane.db.models import Estimate, Issue, IssueEstimateValue, IssueSpendValue
from plane.db.models.estimate import EstimateType
from plane.utils.logged_time import LOGGED_SPEND_TYPES, logged_time_amount
from plane.utils.member_rates import auto_cost_spend, can_see_auto_cost

SUMMED_TYPES = (EstimateType.POINTS, EstimateType.TIME, EstimateType.COST)
SUMMED_VALUE_MESSAGE = "A work item with sub-work items takes this value from their sum"


def has_sub_items(issue_id) -> bool:
    return Issue.issue_objects.filter(parent_id=issue_id).exists()


def parents_among(workspace, issue_ids) -> set:
    """Those of the work items whose own values no longer count."""
    if not issue_ids or not estimate_rollup_enabled(workspace):
        return set()
    return set(Issue.issue_objects.filter(parent_id__in=issue_ids).values_list("parent_id", flat=True))


def summed_value_rejection(issue, estimate):
    """Error body when this work item may not be given a value in this estimate, else None."""
    if estimate.type not in SUMMED_TYPES or not has_sub_items(issue.pk):
        return None
    if not estimate_rollup_enabled(issue.workspace):
        return None
    return {"error": SUMMED_VALUE_MESSAGE}


def clear_own_values(issue_id) -> None:
    """Drop the points, time and cost (estimate and spend) of a work item that has sub-work items."""
    issue = Issue.objects.filter(pk=issue_id).select_related("workspace", "estimate_point__estimate").first()
    if issue is None or not has_sub_items(issue_id) or not estimate_rollup_enabled(issue.workspace):
        return
    # whoever added the sub-work item is the one who cleared these
    user = get_current_user()
    actor_id = user.pk if user is not None and user.is_authenticated else None
    point = issue.estimate_point
    if point is not None and point.estimate.type in SUMMED_TYPES:
        # an update, so that clearing does not run the save hooks of the parent
        Issue.objects.filter(pk=issue_id).update(estimate_point=None)
        record_estimate_change(issue, actor_id, f"estimate_{point.estimate.type}", point.estimate_id, point.value, None)
    for model, field in ((IssueEstimateValue, "estimate_value"), (IssueSpendValue, "spend")):
        rows = model.objects.filter(issue_id=issue_id, estimate__type__in=SUMMED_TYPES)
        for row in rows.select_related("estimate_point"):
            old = row.estimate_point.value if row.estimate_point is not None else getattr(row, "amount", None)
            record_estimate_change(issue, actor_id, field, row.estimate_id, old, None)
        rows.delete(soft=False)


def _leaf_ids(issue) -> list:
    seen = {issue.pk}
    level = [issue.pk]
    leaves = []
    while level:
        rows = Issue.issue_objects.filter(project_id=issue.project_id, parent_id__in=level).values_list(
            "id", "parent_id"
        )
        children = [(child, parent) for child, parent in rows if child not in seen]
        with_children = {parent for _, parent in children}
        leaves.extend(pk for pk in level if pk not in with_children and pk != issue.pk)
        level = [child for child, _ in children]
        seen.update(level)
    return leaves


def _total(values):
    """The sum as plain text, or None when nothing below carries a number."""
    total = None
    for value in values:
        try:
            number = Decimal(str(value))
        except InvalidOperation:
            continue
        if number.is_finite():
            total = number if total is None else total + number
    return None if total is None else format(total.normalize(), "f")


def _logged_time_below(issue, leaves):
    """The time estimate, and the logged time of the leaves in its unit (None when nothing is logged)."""
    if estimate_spend_rejection(issue.workspace) is not None:
        return None, None
    estimate = Estimate.objects.filter(project_id=issue.project_id, last_used=True, type=EstimateType.TIME).first()
    if estimate is None:
        return None, None
    return estimate, logged_time_amount(estimate, leaves)


def _auto_below(issue, leaves, viewer):
    """The cost estimate, and what the logged time of the leaves costs, leaf by leaf."""
    estimate = Estimate.objects.filter(project_id=issue.project_id, last_used=True, type=EstimateType.COST).first()
    if estimate is None or viewer is None or not can_see_auto_cost(viewer, issue.project):
        return None, {}
    return estimate, auto_cost_spend(estimate, issue.workspace, leaves)


def issue_rollup(issue, viewer=None) -> dict:
    """Whether the work item takes its values from below, and the sums per estimate.

    ``viewer`` decides whether cost worked out from members' rates is part of the sum.
    """
    if not has_sub_items(issue.pk) or not estimate_rollup_enabled(issue.workspace):
        return {"has_sub_items": False, "values": []}
    leaves = _leaf_ids(issue)
    estimates = list(
        Estimate.objects.filter(project_id=issue.project_id, last_used=True, type__in=SUMMED_TYPES).values_list(
            "id", flat=True
        )
    )

    # the primary estimate lives on the work item, the others beside it; one value per item either way
    estimated = {}
    for issue_id, estimate_id, value in Issue.issue_objects.filter(
        pk__in=leaves, estimate_point__estimate_id__in=estimates
    ).values_list("id", "estimate_point__estimate_id", "estimate_point__value"):
        estimated[(estimate_id, issue_id)] = value
    for issue_id, estimate_id, value in IssueEstimateValue.objects.filter(
        issue_id__in=leaves, estimate_id__in=estimates
    ).values_list("issue_id", "estimate_id", "estimate_point__value"):
        estimated.setdefault((estimate_id, issue_id), value)

    # time and cost spend are worked out from logged time, so only the other systems are typed in
    spent = {}
    for estimate_id, amount, value in (
        IssueSpendValue.objects.filter(issue_id__in=leaves, estimate_id__in=estimates)
        .exclude(estimate__type__in=LOGGED_SPEND_TYPES)
        .values_list("estimate_id", "amount", "estimate_point__value")
    ):
        spent.setdefault(estimate_id, []).append(amount if amount is not None else value)

    time_estimate, logged = _logged_time_below(issue, leaves)
    if logged is not None:
        spent.setdefault(time_estimate.pk, []).append(logged)

    cost, auto = _auto_below(issue, leaves, viewer)
    priced = [total["amount"] for total in auto.values() if total["amount"] is not None]
    if priced:
        spent.setdefault(cost.pk, []).extend(priced)

    values = []
    for estimate_id in estimates:
        row = {
            "estimate_id": estimate_id,
            "estimate": _total(value for (owner, _), value in estimated.items() if owner == estimate_id),
            "spend": _total(spent.get(estimate_id, [])),
        }
        if time_estimate is not None and estimate_id == time_estimate.pk and logged is not None:
            row["is_auto"] = True
        if auto and estimate_id == cost.pk:
            row["is_auto"] = True
            row["uncovered_seconds"] = sum(total["uncovered_seconds"] for total in auto.values())
        values.append(row)
    return {"has_sub_items": True, "values": values}
