# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Figures of the company dashboard: projects and members over the workspaces a user administers."""

# Python imports
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Django imports
from django.db.models import Count, Exists, OuterRef, Q, Sum

# Module imports
from plane.app.permissions import ROLE
from plane.billing.services.entitlements import (
    company_dashboard_capacity_rejection,
    company_dashboard_cost_rejection,
    company_dashboard_rejection,
    estimate_accuracy_rejection,
    estimate_spend_rejection,
    multi_currency_rate_rejection,
    WORKSPACE_STATE_LOCKED,
    time_allocation_rejection,
    time_tracking_rejection,
    workspace_access_state,
)
from plane.db.models import (
    Issue,
    IssueAssignee,
    IssueWorklog,
    MemberHourlyRate,
    Project,
    ProjectMember,
    WorkspaceMember,
)
from plane.db.models.estimate import EstimateType
from plane.utils.company_modules import modules_at_risk
from plane.utils.estimate_accuracy import classify
from plane.utils.estimate_readings import estimate_readings, rolled_up_parent_ids, spend_readings
from plane.utils.member_rates import can_see_auto_cost, rate_in_force, visible_rate_member_ids
from plane.utils.project_dashboard import CLOSED_GROUPS, progress_percent

VERDICTS = ("accurate", "over", "under")
# capacity of a person: the working days of a period, at their allocated share of a working day
CAPACITY_HOURS_PER_DAY = 8
CAPACITY_WORKDAYS_PER_WEEK = 5
CAPACITY_DAYS_PER_WEEK = 7
# a work item without a state is still to be done
STILL_OPEN = Q(state__isnull=True) | ~Q(state__group__in=CLOSED_GROUPS)


def company_dashboard_scope(user) -> tuple:
    """The workspaces the user administers: those covered, and those their plan leaves out.

    This is the access rule of the dashboard: nothing outside the first list is ever read.
    A locked workspace is in neither list: it is not read, and it is not named here either.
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
        workspace = membership.workspace
        if workspace_access_state(workspace) == WORKSPACE_STATE_LOCKED:
            continue
        target = excluded if company_dashboard_rejection(workspace) else covered
        target.append(workspace)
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
            "open": 0,
            # the capacity figures are None until a project gives the person an allocation
            "allocated_percent": None,
            "capacity_hours": None,
            "utilization_percent": None,
            # None when the viewer may not read the person's rates
            "cost": None,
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


def _period_logs(project_ids: list, zones: dict, todays: dict, days: int, now) -> list:
    """Finished time logs that started inside the period, as (user, project, work item, day, seconds)."""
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
        .values_list("user_id", "project_id", "issue_id", "start_time", "created_at", "duration_seconds")
    )
    period = []
    for user_id, project_id, issue_id, start_time, created_at, seconds in logs:
        day = (start_time or created_at).astimezone(zones[project_id]).date()
        if 0 <= (todays[project_id] - day).days < days:
            period.append((user_id, project_id, issue_id, day, seconds))
    return period


def _add_logged_time(members: dict, period: list) -> None:
    for user_id, _project_id, _issue_id, _day, seconds in period:
        if user_id in members:
            members[user_id]["logged_seconds"] = (members[user_id]["logged_seconds"] or 0) + seconds


def _money(value):
    """A money amount for the response, to the cent; None stays None."""
    return None if value is None else float(round(Decimal(value), 2))


def _priced_logs(period: list, projects_by_id: dict) -> list:
    """Each log priced with the rate its user had on its day, in its project's currency.

    ``amount`` is None when no rate of that currency was in force: the time is then unpriced.
    """
    user_ids = {row[0] for row in period}
    history = defaultdict(list)
    for rate in MemberHourlyRate.objects.filter(member_id__in=user_ids).order_by("-effective_from"):
        history[(rate.workspace_id, rate.member_id)].append(rate)

    multi_currency = {}
    priced = []
    for user_id, project_id, _issue_id, day, seconds in period:
        project = projects_by_id[project_id]
        if project.workspace_id not in multi_currency:
            multi_currency[project.workspace_id] = multi_currency_rate_rejection(project.workspace) is None
        rate = rate_in_force(
            history[(project.workspace_id, user_id)], day, project.currency, multi_currency[project.workspace_id]
        )
        priced.append(
            {
                "user_id": user_id,
                "project_id": project_id,
                "day": day,
                "seconds": seconds,
                "currency": project.currency,
                "amount": None if rate is None else rate.amount * seconds / 3600,
            }
        )
    return priced


def _project_budget(project):
    """The budget of a project: the values of its work items in its primary estimate, when that is a cost.

    Returns the budget (None when no work item carries a value) and how many work items have none.
    """
    estimate = project.estimate
    if estimate is None or estimate.deleted_at is not None or estimate.type != EstimateType.COST:
        return None, 0
    issue_ids = list(
        Issue.issue_objects.filter(project_id=project.id).exclude(is_draft=True).values_list("id", flat=True)
    )
    parents = rolled_up_parent_ids(project, estimate)
    issue_ids = [issue_id for issue_id in issue_ids if issue_id not in parents]
    readings = estimate_readings(project, estimate, issue_ids)
    values = [reading.amount for reading in readings.values() if reading.amount is not None]
    unvalued = len(issue_ids) - len(values)
    return (sum(values, Decimal("0")) if values else None), unvalued


def _cost_block(user, workspaces: list, projects: list, period: list, todays: dict, days: int, now):
    """The cost tab, the priced time of each person, and the people the viewer may read costs of.

    The tab is None when no covered workspace has the cost flag. Projects whose cost the viewer may
    not see are left out and only counted in ``hidden_projects``.
    """
    cost_workspaces = {workspace.id for workspace in workspaces if not company_dashboard_cost_rejection(workspace)}
    if not cost_workspaces:
        return None, {}, set()

    visible_by_workspace = {
        workspace.id: visible_rate_member_ids(user, workspace)
        for workspace in workspaces
        if workspace.id in cost_workspaces
    }
    shown = {}
    hidden = 0
    for project in projects:
        if project.workspace_id not in cost_workspaces:
            continue
        if can_see_auto_cost(user, project):
            shown[project.id] = project
        else:
            hidden += 1

    priced = _priced_logs([row for row in period if row[1] in shown], shown)
    spent, unpriced = defaultdict(Decimal), defaultdict(int)
    for item in priced:
        if item["amount"] is None:
            unpriced[item["project_id"]] += item["seconds"]
        else:
            spent[item["project_id"]] += item["amount"]

    rows, totals = [], {}
    for project in sorted(shown.values(), key=lambda item: item.name.lower()):
        budget, unvalued = _project_budget(project)
        if budget is None and project.id not in spent and project.id not in unpriced:
            continue
        actual, unpriced_seconds = spent[project.id], unpriced[project.id]
        # a percentage is only meaningful when every second of the work is priced
        used = round(actual * 100 / budget) if budget and not unpriced_seconds else None
        rows.append(
            {
                "id": str(project.id),
                "name": project.name,
                "workspace_slug": project.workspace.slug,
                "currency": project.currency,
                "budget": _money(budget),
                "actual": _money(actual),
                "used_percent": used,
                "unpriced_seconds": unpriced_seconds,
                "unvalued_items": unvalued,
            }
        )
        total = totals.setdefault(project.currency, {"budget": None, "actual": Decimal("0"), "unpriced_seconds": 0})
        if budget is not None:
            total["budget"] = (total["budget"] or Decimal("0")) + budget
        total["actual"] += actual
        total["unpriced_seconds"] += unpriced_seconds

    zone_today = now.astimezone(zone_of(user.user_timezone)).date()
    weeks = (days + 6) // 7
    weekly = defaultdict(Decimal)
    for item in priced:
        if item["amount"] is not None and item["project_id"] in shown:
            weekly[((todays[item["project_id"]] - item["day"]).days // 7, item["currency"])] += item["amount"]
    currencies = sorted(totals)
    trend = [
        {
            "start": (zone_today - timedelta(days=min(week * 7 + 6, days - 1))).isoformat(),
            "end": (zone_today - timedelta(days=week * 7)).isoformat(),
            "currency": currency,
            "actual": _money(weekly[(week, currency)]),
        }
        for week in reversed(range(weeks))
        for currency in currencies
    ]

    block = {
        "currencies": [
            {
                "currency": currency,
                "budget": _money(total["budget"]),
                "actual": _money(total["actual"]),
                "unpriced_seconds": total["unpriced_seconds"],
            }
            for currency, total in sorted(totals.items())
        ],
        "projects": rows,
        "trend": trend,
        "hidden_projects": hidden,
    }

    # a person's priced time is read only where the viewer may read rates
    person_costs = defaultdict(lambda: defaultdict(Decimal))
    for item in priced:
        project = shown.get(item["project_id"])
        if item["amount"] is not None and project is not None:
            if item["user_id"] in visible_by_workspace[project.workspace_id]:
                person_costs[item["user_id"]][item["currency"]] += item["amount"]
    visible_people = set().union(*visible_by_workspace.values())
    return block, person_costs, visible_people


def _apply_costs(members: dict, person_costs: dict, visible_people: set) -> None:
    for user_id, row in members.items():
        if user_id in visible_people:
            row["cost"] = [
                {"currency": currency, "amount": _money(amount)}
                for currency, amount in sorted(person_costs.get(user_id, {}).items())
            ]


def _apply_capacity(members: dict, workspaces: list, projects: list, days: int) -> bool:
    """Each person's allocated share of the projects, and how much of their capacity they logged.

    Returns whether any covered workspace may show capacity.
    """
    capacity_workspaces = {
        workspace.id
        for workspace in workspaces
        if not company_dashboard_capacity_rejection(workspace) and time_allocation_rejection(workspace) is None
    }
    project_ids = [project.id for project in projects if project.workspace_id in capacity_workspaces]
    if not project_ids:
        return False
    totals = (
        ProjectMember.objects.filter(
            project_id__in=project_ids,
            is_active=True,
            time_allocation_percent__isnull=False,
            member__is_bot=False,
        )
        .order_by()
        .values("member_id")
        .annotate(total=Sum("time_allocation_percent"))
    )
    period_hours = days * CAPACITY_WORKDAYS_PER_WEEK / CAPACITY_DAYS_PER_WEEK * CAPACITY_HOURS_PER_DAY
    for row in totals:
        member = members.get(row["member_id"])
        if member is None:
            continue
        member["allocated_percent"] = row["total"]
        member["capacity_hours"] = round(period_hours * row["total"] / 100, 2)
        if member["logged_seconds"] is not None and member["capacity_hours"] > 0:
            member["utilization_percent"] = round(member["logged_seconds"] * 100 / (member["capacity_hours"] * 3600))
    return True


def _add_open_work(members: dict, project_ids: list) -> None:
    """Open work items each person is assigned to, in the projects covered."""
    open_ids = list(Issue.issue_objects.filter(STILL_OPEN, project_id__in=project_ids).values_list("id", flat=True))
    for user_ids in _assignees(open_ids).values():
        for user_id in user_ids:
            if user_id in members:
                members[user_id]["open"] += 1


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
    period = _period_logs(
        [project.id for project in projects if project.workspace_id in tracked], zones, todays, days, now
    )
    _add_logged_time(members, period)
    _add_open_work(members, [project.id for project in projects])
    cost, person_costs, visible_people = _cost_block(user, workspaces, projects, period, todays, days, now)
    _apply_costs(members, person_costs, visible_people)
    capacity = _apply_capacity(members, workspaces, projects, days)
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
        "cost": cost,
        "columns": {
            "logged_time": bool(tracked),
            "accuracy": bool(measurable),
            "cost": cost is not None,
            "capacity": capacity,
        },
    }
