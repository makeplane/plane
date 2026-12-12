# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Figures of the team dashboard: what each team and each of its members did over a date range.

A team has only members, so its work is the work of its members in every project of the workspace that is not
archived. Facts are read once per work item and then added up per member and per team; a team is the union of
its members' items, so an item two of them share counts once.
"""

# Python imports
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from datetime import timezone as dt_timezone
from decimal import Decimal

# Django imports
from django.db.models import Q

# Module imports
from plane.billing.services.entitlements import (
    estimate_spend_rejection,
    estimate_type_rejection,
    time_tracking_rejection,
)
from plane.db.models import Estimate, Issue, IssueAssignee, IssueWorklog, Project, Team, TeamMember, WorkspaceMember
from plane.db.models.estimate import EstimateTimeUnit, EstimateType
from plane.utils.company_dashboard import zone_of
from plane.utils.estimate_readings import estimate_readings, rolled_up_parent_ids, spend_readings
from plane.utils.logged_time import UNIT_SECONDS, logged_time_amounts_by_issue
from plane.utils.member_rates import can_see_auto_cost

VIEWS = ("points", "time", "cost", "categories")


def _window(start: date, end: date) -> tuple:
    """UTC moments wide enough to hold every project's calendar days from ``start`` to ``end``."""
    return (
        datetime.combine(start - timedelta(days=2), time.min, dt_timezone.utc),
        datetime.combine(end + timedelta(days=3), time.min, dt_timezone.utc),
    )


def _assigned_to(member_ids):
    return IssueAssignee.objects.filter(assignee_id__in=member_ids, deleted_at__isnull=True).values("issue_id")


def _per_member(issue_ids, member_ids) -> dict:
    grouped = defaultdict(set)
    rows = IssueAssignee.objects.filter(
        issue_id__in=issue_ids, assignee_id__in=member_ids, deleted_at__isnull=True
    ).values_list("issue_id", "assignee_id")
    for issue_id, user_id in rows:
        grouped[user_id].add(issue_id)
    return grouped


def _delivered(zones: dict, member_ids: list, start: date, end: date) -> dict:
    """Work items of the members completed inside the range, archived or not."""
    since, until = _window(start, end)
    rows = Issue.objects.filter(
        project_id__in=list(zones),
        state__group="completed",
        is_draft=False,
        completed_at__gte=since,
        completed_at__lt=until,
        pk__in=_assigned_to(member_ids),
    ).values("id", "project_id", "target_date", "completed_at")
    items = {}
    for row in rows:
        row["day"] = row["completed_at"].astimezone(zones[row["project_id"]]).date()
        if start <= row["day"] <= end:
            items[row["id"]] = row
    return items


def _overdue_ids(zones: dict, member_ids: list, end: date, now) -> set:
    """Work due before the last day of the range and not completed by then, judged no later than today.

    Reopened work is not traced.
    """
    rows = (
        Issue.objects.filter(
            Q(state__isnull=True) | ~Q(state__group="completed") | Q(completed_at__gte=_window(end, end)[0]),
            project_id__in=list(zones),
            is_draft=False,
            target_date__lt=end,
            pk__in=_assigned_to(member_ids),
        )
        .exclude(state__group__in=("cancelled", "triage"))
        .values("id", "project_id", "target_date", "created_at", "completed_at", "archived_at", "state__group")
    )
    late = set()
    for row in rows:
        zone = zones[row["project_id"]]
        cut = min(end, now.astimezone(zone).date())
        if row["target_date"] >= cut or row["created_at"].astimezone(zone).date() > cut:
            continue
        if row["state__group"] == "completed":
            if row["completed_at"] is None or row["completed_at"].astimezone(zone).date() <= cut:
                continue
        elif row["archived_at"] is not None:
            continue
        late.add(row["id"])
    return late


def _logged_seconds(zones: dict, member_ids: list, start: date, end: date) -> Counter:
    """The members' own finished time logs that started inside the range, whatever the work item."""
    since, until = _window(start, end)
    logs = (
        IssueWorklog.objects.filter(
            Q(start_time__gte=since, start_time__lt=until)
            | Q(start_time__isnull=True, created_at__gte=since, created_at__lt=until),
            project_id__in=list(zones),
            user_id__in=member_ids,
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
    totals = Counter()
    for user_id, project_id, start_time, created_at, seconds in logs:
        if start <= (start_time or created_at).astimezone(zones[project_id]).date() <= end:
            totals[user_id] += seconds
    return totals


def _allowed_views(workspace) -> dict:
    """Whether the plan lets each view be filled. Comparing needs spend, the types have their own flags."""
    spend = not estimate_spend_rejection(workspace)
    return {
        EstimateType.POINTS: spend,
        EstimateType.TIME: spend and not estimate_type_rejection(workspace, EstimateType.TIME),
        EstimateType.COST: spend and not estimate_type_rejection(workspace, EstimateType.COST),
        EstimateType.CATEGORIES: True,
    }


def _pairs(project, estimate, issue_ids: list) -> dict:
    """``(estimated, spent)`` of the work items that have both. Time is in hours."""
    parents = rolled_up_parent_ids(project, estimate)
    issue_ids = [issue_id for issue_id in issue_ids if issue_id not in parents]
    estimates = estimate_readings(project, estimate, issue_ids)
    if estimate.type == EstimateType.TIME:
        # read in hours from the logs, as rounding in days or weeks would lose real time
        hours = logged_time_amounts_by_issue(Estimate(time_unit=EstimateTimeUnit.HOUR.value), issue_ids)
        unit = UNIT_SECONDS[estimate.time_unit or EstimateTimeUnit.HOUR.value]
        return {
            issue_id: (reading.amount * unit / 3600, hours[issue_id])
            for issue_id, reading in estimates.items()
            if reading.amount is not None and issue_id in hours
        }
    spends = spend_readings(project, estimate, issue_ids)
    return {
        issue_id: (reading.amount, spends[issue_id].amount)
        for issue_id, reading in estimates.items()
        if reading.amount is not None and issue_id in spends and spends[issue_id].amount is not None
    }


def _estimate_facts(user, workspace, projects: dict, delivered: dict) -> tuple:
    """What each delivered item says in each view, and whether the view can be shown at all."""
    delivered_by_project = defaultdict(list)
    for item in delivered.values():
        delivered_by_project[item["project_id"]].append(item["id"])

    allowed = _allowed_views(workspace)
    used, shown = set(), set()
    facts = defaultdict(dict)
    estimates = Estimate.objects.filter(project_id__in=list(projects), last_used=True, type__in=VIEWS)
    for estimate in estimates:
        project = projects[estimate.project_id]
        used.add(estimate.type)
        if not allowed[estimate.type]:
            continue
        if estimate.type == EstimateType.COST and not can_see_auto_cost(user, project):
            continue
        shown.add(estimate.type)
        issue_ids = delivered_by_project.get(project.id)
        if not issue_ids:
            continue
        if estimate.type == EstimateType.CATEGORIES:
            for issue_id, reading in estimate_readings(project, estimate, issue_ids).items():
                facts[issue_id]["categories"] = reading.label.strip()
            continue
        for issue_id, pair in _pairs(project, estimate, issue_ids).items():
            facts[issue_id][estimate.type] = (*pair, estimate.currency)

    views = {view: "ok" if view in shown else "not_available" if view in used else "no_attribute" for view in VIEWS}
    return facts, views


def _comparison(pairs: list) -> dict:
    return {
        "estimated": float(round(sum((pair[0] for pair in pairs), Decimal(0)), 2)),
        "spent": float(round(sum((pair[1] for pair in pairs), Decimal(0)), 2)),
        "measured": len(pairs),
    }


def _figures(issue_ids: set, late_ids: set, logged, delivered: dict, facts: dict) -> dict:
    items = [delivered[issue_id] for issue_id in issue_ids]
    dated = [item for item in items if item["target_date"] is not None]
    found = defaultdict(list)
    for issue_id in issue_ids:
        for view, fact in facts.get(issue_id, {}).items():
            found[view].append(fact)
    currencies = sorted({fact[2] for fact in found["cost"]})
    return {
        "delivered": len(items),
        "with_due_date": len(dated),
        "on_time": sum(1 for item in dated if item["day"] <= item["target_date"]),
        "overdue": len(late_ids),
        "logged_seconds": logged,
        "points": _comparison(found["points"]),
        "time": _comparison(found["time"]),
        "cost": [
            {"currency": currency, **_comparison([fact for fact in found["cost"] if fact[2] == currency])}
            for currency in currencies
        ],
        "categories": dict(Counter(found["categories"])),
    }


def _weeks(items: list, start: date, last: date) -> list:
    """Delivered work per week, oldest first. Weeks are counted back from ``last``, so the newest is whole."""
    if last < start:
        return []
    count = ((last - start).days + 7) // 7
    # a project ahead of the viewer can have finished work "tomorrow": it belongs to the newest week
    totals = Counter(max((last - item["day"]).days, 0) // 7 for item in items)
    return [
        {
            "start": max(start, last - timedelta(days=week * 7 + 6)).isoformat(),
            "end": (last - timedelta(days=week * 7)).isoformat(),
            "delivered": totals[week],
        }
        for week in reversed(range(count))
    ]


def build_team_dashboard(user, workspace, start: date, end: date, now) -> dict:
    """The figures of one workspace, which the caller has already authorized. Both ends are included."""
    memberships = WorkspaceMember.objects.filter(
        workspace=workspace, is_active=True, member__is_bot=False
    ).select_related("member", "member__avatar_asset")
    people = {membership.member_id: membership.member for membership in memberships}
    teams = list(Team.objects.filter(workspace=workspace).order_by("name", "id"))
    team_members = defaultdict(set)
    for team_id, user_id in TeamMember.objects.filter(team__in=teams).values_list("team_id", "member_id"):
        if user_id in people:
            team_members[team_id].add(user_id)
    member_ids = sorted(
        set().union(*team_members.values()) if team_members else set(),
        key=lambda user_id: (people[user_id].display_name.lower(), str(user_id)),
    )

    projects = {
        project.id: project
        for project in Project.objects.filter(workspace=workspace, archived_at__isnull=True).select_related("workspace")
    }
    zones = {project_id: zone_of(project.timezone) for project_id, project in projects.items()}
    delivered = _delivered(zones, member_ids, start, end)
    late = _overdue_ids(zones, member_ids, end, now)
    delivered_by_member = _per_member(list(delivered), member_ids)
    late_by_member = _per_member(list(late), member_ids)
    tracked = not time_tracking_rejection(workspace)
    logged = _logged_seconds(zones, member_ids, start, end) if tracked else Counter()
    facts, views = _estimate_facts(user, workspace, projects, delivered)

    def figures(user_ids):
        return _figures(
            set().union(*(delivered_by_member.get(user_id, set()) for user_id in user_ids)),
            set().union(*(late_by_member.get(user_id, set()) for user_id in user_ids)),
            sum(logged[user_id] for user_id in user_ids) if tracked else None,
            delivered,
            facts,
        )

    # the team rows cannot be added up: people sit in several teams and work items have several assignees
    today = now.astimezone(zone_of(user.user_timezone)).date()
    overall = {
        "delivered": len(delivered),
        # weeks that have not happened would read as a fall
        "weeks": _weeks(list(delivered.values()), start, min(end, today)),
        "categories": dict(Counter(fact["categories"] for fact in facts.values() if "categories" in fact)),
    }

    return {
        "overall": overall,
        "teams": [
            {
                "id": str(team.id),
                "name": team.name,
                "member_ids": [str(user_id) for user_id in member_ids if user_id in team_members[team.id]],
                "figures": figures(team_members[team.id]),
            }
            for team in teams
        ],
        "members": [
            {
                "id": str(user_id),
                "display_name": people[user_id].display_name,
                "avatar_url": people[user_id].avatar_url,
                "figures": figures([user_id]),
            }
            for user_id in member_ids
        ],
        "views": views,
        "logged_time": tracked,
        "category_values": sorted(
            {fact["categories"] for fact in facts.values() if "categories" in fact}, key=str.lower
        ),
    }
