# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The figures of the project dashboard, and which work items a user may count."""

# Python imports
from datetime import date

# Django imports
from django.db.models import Count, Q, QuerySet

# Module imports
from plane.app.permissions import ROLE
from plane.db.models import Issue, ProjectMember

STATE_GROUPS = ("backlog", "unstarted", "started", "completed", "cancelled")
PRIORITIES = ("urgent", "high", "medium", "low", "none")
CLOSED_GROUPS = ("completed", "cancelled")


def visible_work_items(project, user) -> QuerySet:
    """The project's work items the user may count: a guest without "view all" only counts their own."""
    issues = Issue.issue_objects.filter(project_id=project.id, workspace_id=project.workspace_id)
    is_guest = ProjectMember.objects.filter(
        project_id=project.id, member=user, role=ROLE.GUEST.value, is_active=True
    ).exists()
    if is_guest and not project.guest_view_all_features:
        issues = issues.filter(created_by_id=user.id)
    return issues


def progress_percent(completed: int, total: int, cancelled: int) -> int:
    """Whole percent of the work that was not cancelled, rounded half up."""
    countable = total - cancelled
    return (completed * 200 + countable) // (2 * countable) if countable else 0


def project_dashboard_figures(issues: QuerySet, today: date) -> dict:
    """Counts by state group and priority, the overdue count and the progress percent."""
    aggregates = {"total": Count("id")}
    for group in STATE_GROUPS:
        condition = Q(state__group=group)
        # a work item without a state is counted as backlog, so the groups add up to the total
        if group == "backlog":
            condition |= Q(state__isnull=True)
        aggregates[group] = Count("id", filter=condition)
    for priority in PRIORITIES:
        aggregates[f"priority_{priority}"] = Count("id", filter=Q(priority=priority))
    aggregates["overdue"] = Count(
        "id", filter=Q(target_date__lt=today) & (Q(state__isnull=True) | ~Q(state__group__in=CLOSED_GROUPS))
    )

    row = issues.aggregate(**aggregates)
    figures = {key: row[key] for key in ("total", *STATE_GROUPS, "overdue")}
    figures["priority"] = {priority: row[f"priority_{priority}"] for priority in PRIORITIES}
    figures["progress"] = progress_percent(row["completed"], row["total"], row["cancelled"])
    return figures
