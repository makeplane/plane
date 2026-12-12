# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Figures of the company dashboard: projects and members over the workspaces a user administers."""

# Python imports
from collections import defaultdict
from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Django imports
from django.db.models import Count, Exists, OuterRef, Q

# Module imports
from plane.app.permissions import ROLE
from plane.billing.services.entitlements import (
    company_dashboard_rejection,
    estimate_accuracy_rejection,
    estimate_spend_rejection,
    time_tracking_rejection,
)
from plane.db.models import Issue, IssueAssignee, IssueWorklog, Project, ProjectMember, WorkspaceMember
from plane.db.models.estimate import EstimateType
from plane.utils.company_modules import modules_at_risk
from plane.utils.estimate_accuracy import classify
from plane.utils.estimate_readings import estimate_readings, rolled_up_parent_ids, spend_readings
from plane.utils.member_rates import can_see_auto_cost
from plane.utils.project_dashboard import CLOSED_GROUPS, progress_percent

VERDICTS = ("accurate", "over", "under")
# a work item without a state is still to be done
STILL_OPEN = Q(state__isnull=True) | ~Q(state__group__in=CLOSED_GROUPS)


def company_dashboard_scope(user) -> tuple:
    """The workspaces the user administers: those covered, and those their plan leaves out.

    This is the access rule of the dashboard: nothing outside the first list is ever read.
    """
    memberships = (
        WorkspaceMember.objects.filter(
            member=user, role=ROLE.ADMIN.value, is_active=True, workspace__deleted_at__isnull=True
        )
        .select_related("workspace")
        .order_by("workspace__name")
    )
    covered, excluded = [], []
    for membership in memberships:
        target = excluded if company_dashboard_rejection(membership.workspace) else covered
        target.append(membership.workspace)
    return covered, excluded


def zone_of(name):
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def _by_today(todays: dict) -> dict:
    """Project ids by their calendar day: at most three days exist at once, so queries stay few."""
    grouped = defaultdict(list)
    for project_id, today in todays.items():
        grouped[today].append(project_id)
    return grouped


def _current_figures(todays: dict) -> dict:
    """Counts of each project as of now, by the same rules as the project dashboard."""
    figures = {}
    # removing a member only deactivates the membership, so an assignment alone does not mean someone owns the work
    active_member = ProjectMember.objects.filter(
        project_id=OuterRef("project_id"), member_id=OuterRef("assignee_id"), is_active=True
    )
    owners = IssueAssignee.objects.filter(Exists(active_member), issue_id=OuterRef("pk"), deleted_at__isnull=True)
    unassigned = ~Q(Exists(owners))
    for today, project_ids in _by_today(todays).items():
        week_ago, month_ago = today - timedelta(days=7), today - timedelta(days=30)
        rows = (
            Issue.issue_objects.filter(project_id__in=project_ids)
            # the model's ordering would otherwise split the groups
            .order_by()
            .values("project_id")
            .annotate(
                total=Count("id"),
                completed=Count("id", filter=Q(state__group="completed")),
                cancelled=Count("id", filter=Q(state__group="cancelled")),
                open=Count("id", filter=STILL_OPEN),
                overdue=Count("id", filter=STILL_OPEN & Q(target_date__lt=today)),
                # days past due: 1-7, 8-30, more than 30
                overdue_week=Count("id", filter=STILL_OPEN & Q(target_date__lt=today, target_date__gte=week_ago)),
                overdue_month=Count("id", filter=STILL_OPEN & Q(target_date__lt=week_ago, target_date__gte=month_ago)),
                overdue_older=Count("id", filter=STILL_OPEN & Q(target_date__lt=month_ago)),
                without_assignee=Count("id", filter=STILL_OPEN & unassigned),
                without_due_date=Count("id", filter=STILL_OPEN & Q(target_date__isnull=True)),
            )
        )
        figures.update({row["project_id"]: row for row in rows})
    return figures


def _delivered_items(zones: dict, todays: dict, days: int, now) -> list:
    """Work items completed inside the period, archived or not, each with its ``age`` in days."""
    rows = Issue.objects.filter(
        project_id__in=list(zones),
        state__group="completed",
        is_draft=False,
        # wider than the period: the exact day depends on each project's timezone
        completed_at__gte=now - timedelta(days=days + 2),
    ).values("id", "project_id", "target_date", "completed_at")

    items = []
    for row in rows:
        project_id = row["project_id"]
        row["day"] = row["completed_at"].astimezone(zones[project_id]).date()
        row["age"] = (todays[project_id] - row["day"]).days
        if 0 <= row["age"] < days:
            items.append(row)
    return items


def _created_ages(zones: dict, todays: dict, days: int, now) -> list:
    """The age in days of each work item created inside the period, leaving out those now cancelled."""
    rows = (
        Issue.objects.filter(project_id__in=list(zones), is_draft=False, created_at__gte=now - timedelta(days=days + 2))
        .exclude(state__group__in=("cancelled", "triage"))
        .values_list("project_id", "created_at")
    )
    ages = (
        (todays[project_id] - created_at.astimezone(zones[project_id]).date()).days for project_id, created_at in rows
    )
    return [age for age in ages if 0 <= age < days]


def _estimate_presence(projects: list) -> tuple:
    """Open work items that could carry a primary estimate, and how many of them do not."""
    estimable = without = 0
    for project in projects:
        estimate = project.estimate
        if estimate is None or estimate.deleted_at is not None:
            continue
        rows = dict(
            Issue.issue_objects.filter(STILL_OPEN, project_id=project.id).values_list(
                "id", "estimate_point__estimate_id"
            )
        )
        if not rows:
            continue
        for issue_id in rolled_up_parent_ids(project, estimate):
            rows.pop(issue_id, None)
        estimable += len(rows)
        without += sum(1 for estimate_id in rows.values() if estimate_id != estimate.id)
    return estimable, without


def _trend(items: list, created: list, days: int, today) -> list:
    """Created and delivered work per week, oldest first. Weeks are counted back from today."""
    delivered_counts, created_counts = defaultdict(int), defaultdict(int)
    for item in items:
        delivered_counts[item["age"] // 7] += 1
    for age in created:
        created_counts[age // 7] += 1
    return [
        {
            "start": (today - timedelta(days=min(week * 7 + 6, days - 1))).isoformat(),
            "end": (today - timedelta(days=week * 7)).isoformat(),
            "delivered": delivered_counts[week],
            "created": created_counts[week],
        }
        for week in reversed(range((days + 6) // 7))
    ]


def _member_rows(workspaces: list, tracked: set) -> dict:
    """One row per active person of the workspaces, whatever they did.

    ``logged_seconds`` is None for someone who belongs to no workspace where time can be logged:
    a zero would read as "logged nothing".
    """
    memberships = WorkspaceMember.objects.filter(
        workspace_id__in=[workspace.id for workspace in workspaces], is_active=True, member__is_bot=False
    ).select_related("member", "member__avatar_asset")
    rows = {}
    for membership in memberships:
        user = membership.member
        row = rows.get(user.id)
        if row is not None:
            if membership.workspace_id in tracked and row["logged_seconds"] is None:
                row["logged_seconds"] = 0
            continue
        rows[user.id] = {
            "id": str(user.id),
            "display_name": user.display_name,
            "avatar_url": user.avatar_url,
            "delivered": 0,
            "on_time": 0,
            "with_due_date": 0,
            "overdue": 0,
            "logged_seconds": 0 if membership.workspace_id in tracked else None,
            "accuracy": {"measured": 0, **{verdict: 0 for verdict in VERDICTS}},
        }
    return rows


def _assignees(issue_ids) -> dict:
    grouped = defaultdict(list)
    rows = IssueAssignee.objects.filter(issue_id__in=issue_ids, deleted_at__isnull=True)
    for issue_id, user_id in rows.values_list("issue_id", "assignee_id"):
        grouped[issue_id].append(user_id)
    return grouped


def _add_delivery(members: dict, delivered: list, assignees: dict) -> None:
    for item in delivered:
        for user_id in assignees.get(item["id"], []):
            row = members.get(user_id)
            if row is None:
                continue
            row["delivered"] += 1
            if item["target_date"] is not None:
                row["with_due_date"] += 1
                row["on_time"] += item["day"] <= item["target_date"]


def _add_overdue(members: dict, todays: dict) -> None:
    for today, project_ids in _by_today(todays).items():
        late = Issue.issue_objects.filter(STILL_OPEN, project_id__in=project_ids, target_date__lt=today)
        for user_ids in _assignees(late.values("id")).values():
            for user_id in user_ids:
                if user_id in members:
                    members[user_id]["overdue"] += 1


def _add_logged_time(members: dict, project_ids: list, zones: dict, todays: dict, days: int, now) -> None:
    """Finished time logs that started inside the period."""
    since = now - timedelta(days=days + 2)
    logs = (
        IssueWorklog.objects.filter(
            Q(start_time__gte=since) | Q(start_time__isnull=True, created_at__gte=since),
            project_id__in=project_ids,
            deleted_at__isnull=True,
            issue__deleted_at__isnull=True,
            is_running=False,
            is_paused=False,
            duration_seconds__gt=0,
        )
        .exclude(issue__is_draft=True)
        .exclude(issue__state__group="triage")
        .values_list("user_id", "project_id", "start_time", "created_at", "duration_seconds")
    )
    for user_id, project_id, start_time, created_at, seconds in logs:
        day = (start_time or created_at).astimezone(zones[project_id]).date()
        if user_id in members and 0 <= (todays[project_id] - day).days < days:
            members[user_id]["logged_seconds"] = (members[user_id]["logged_seconds"] or 0) + seconds


def _project_verdicts(user, project, issue_ids: list):
    """The verdict of each measured work item on the primary attribute, or None when it cannot be measured."""
    estimate = project.estimate
    if estimate is None or estimate.deleted_at is not None:
        return None
    if estimate.type == EstimateType.COST and not can_see_auto_cost(user, project):
        return None
    if not issue_ids:
        return {}
    parents = rolled_up_parent_ids(project, estimate)
    issue_ids = [issue_id for issue_id in issue_ids if issue_id not in parents]
    estimates = estimate_readings(project, estimate, issue_ids)
    spends = spend_readings(project, estimate, issue_ids)
    verdicts = {
        issue_id: classify(estimate.type, estimates.get(issue_id), spends.get(issue_id)) for issue_id in issue_ids
    }
    return {issue_id: verdict for issue_id, verdict in verdicts.items() if verdict in VERDICTS}


def build_company_dashboard(user, workspaces: list, days: int, now) -> dict:
    """The figures over the given workspaces, which the caller has already authorized."""
    projects = list(
        Project.objects.filter(
            workspace_id__in=[workspace.id for workspace in workspaces], archived_at__isnull=True
        ).select_related("workspace", "estimate")
    )
    zones = {project.id: zone_of(project.timezone) for project in projects}
    todays = {project.id: now.astimezone(zones[project.id]).date() for project in projects}
    figures = _current_figures(todays)
    delivered = _delivered_items(zones, todays, days, now)

    delivered_by_project = defaultdict(list)
    for item in delivered:
        delivered_by_project[item["project_id"]].append(item["id"])

    tracked = {workspace.id for workspace in workspaces if not time_tracking_rejection(workspace)}
    measurable = {
        workspace.id
        for workspace in workspaces
        if not estimate_accuracy_rejection(workspace) and not estimate_spend_rejection(workspace)
    }
    members = _member_rows(workspaces, tracked)
    assignees = _assignees([item["id"] for item in delivered])
    _add_delivery(members, delivered, assignees)
    _add_overdue(members, todays)
    _add_logged_time(
        members, [project.id for project in projects if project.workspace_id in tracked], zones, todays, days, now
    )
    joined = set(
        ProjectMember.objects.filter(member=user, is_active=True, project_id__in=list(zones)).values_list(
            "project_id", flat=True
        )
    )

    rows = []
    for project in projects:
        counts = figures.get(project.id, {})
        accuracy = None
        if project.workspace_id in measurable:
            verdicts = _project_verdicts(user, project, delivered_by_project[project.id])
            if verdicts is not None:
                measured = len(verdicts)
                accurate = sum(1 for verdict in verdicts.values() if verdict == "accurate")
                percent = (accurate * 200 + measured) // (2 * measured) if measured else None
                accuracy = {"measured": measured, "accurate_percent": percent}
                for issue_id, verdict in verdicts.items():
                    for user_id in assignees.get(issue_id, []):
                        if user_id in members:
                            members[user_id]["accuracy"]["measured"] += 1
                            members[user_id]["accuracy"][verdict] += 1
        rows.append(
            {
                "id": str(project.id),
                "name": project.name,
                "identifier": project.identifier,
                "workspace_slug": project.workspace.slug,
                "is_member": project.id in joined,
                "progress": progress_percent(
                    counts.get("completed", 0), counts.get("total", 0), counts.get("cancelled", 0)
                ),
                "open": counts.get("open", 0),
                "overdue": counts.get("overdue", 0),
                "delivered": len(delivered_by_project[project.id]),
                "accuracy": accuracy,
            }
        )
    rows.sort(key=lambda row: (-row["overdue"], row["progress"], row["name"].lower()))

    def total(name):
        return sum(counts[name] for counts in figures.values())

    estimable, without_estimate = _estimate_presence(projects)
    created = _created_ages(zones, todays, days, now)

    return {
        "summary": {
            "projects": len(rows),
            "open": sum(row["open"] for row in rows),
            "delivered": len(delivered),
            "overdue": sum(row["overdue"] for row in rows),
        },
        "trend": _trend(delivered, created, days, now.astimezone(zone_of(user.user_timezone)).date()),
        "overdue_age": {
            "week": total("overdue_week"),
            "month": total("overdue_month"),
            "older": total("overdue_older"),
        },
        "planning": {
            "open": total("open"),
            "without_assignee": total("without_assignee"),
            "without_due_date": total("without_due_date"),
            "estimable": estimable,
            "without_estimate": without_estimate,
        },
        "projects": rows,
        "modules": modules_at_risk(projects, todays, zones, joined),
        "members": sorted(members.values(), key=lambda row: (row["display_name"].lower(), row["id"])),
        "columns": {"logged_time": bool(tracked), "accuracy": bool(measurable)},
    }
