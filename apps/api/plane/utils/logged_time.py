# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Spent time of work items, worked out from their logged time.

Time and cost spend is never typed in: it is the sum of the finished time logs, so the
time tracking and the log time are the only places a spend comes from.
"""

# Python imports
from decimal import ROUND_HALF_UP, Decimal

# Django imports
from django.db.models import Sum

# Module imports
from plane.db.models import IssueWorklog
from plane.db.models.estimate import EstimateTimeUnit, EstimateType

# Spend of these estimate systems is worked out from logged time, never edited.
LOGGED_SPEND_TYPES = (EstimateType.TIME, EstimateType.COST)
LOGGED_SPEND_MESSAGE = "Spent time and cost come from logged time, they cannot be edited"

CENT = Decimal("0.01")

# seconds in one unit of a time estimate; a day is 24 hours and a month is 30 days
UNIT_SECONDS = {
    EstimateTimeUnit.HOUR.value: 60 * 60,
    EstimateTimeUnit.DAY.value: 24 * 60 * 60,
    EstimateTimeUnit.WEEK.value: 7 * 24 * 60 * 60,
    EstimateTimeUnit.MONTH.value: 30 * 24 * 60 * 60,
}


def logged_time_amount(estimate, issue_ids):
    """Finished logged time of the work items, in the unit of a time estimate.

    Running and paused timers do not count yet. None when no finished time is logged.
    """
    seconds = (
        IssueWorklog.objects.filter(
            issue_id__in=issue_ids,
            deleted_at__isnull=True,
            is_running=False,
            is_paused=False,
            duration_seconds__gt=0,
        ).aggregate(total=Sum("duration_seconds"))["total"]
        or 0
    )
    if seconds <= 0:
        return None
    unit = UNIT_SECONDS[estimate.time_unit or EstimateTimeUnit.HOUR.value]
    return (Decimal(seconds) / Decimal(unit)).quantize(CENT, rounding=ROUND_HALF_UP)


def logged_time_amounts_by_issue(estimate, issue_ids):
    """Finished logged time of each work item, in the unit of a time estimate.

    Work items without finished time are left out, the same as ``logged_time_amount``.
    """
    rows = (
        IssueWorklog.objects.filter(
            issue_id__in=issue_ids,
            deleted_at__isnull=True,
            is_running=False,
            is_paused=False,
            duration_seconds__gt=0,
        )
        .values("issue_id")
        .annotate(total=Sum("duration_seconds"))
    )
    unit = UNIT_SECONDS[estimate.time_unit or EstimateTimeUnit.HOUR.value]
    return {
        row["issue_id"]: (Decimal(row["total"]) / Decimal(unit)).quantize(CENT, rounding=ROUND_HALF_UP)
        for row in rows
        if row["total"] and row["total"] > 0
    }
