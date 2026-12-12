# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The modules of the company dashboard that are late or will not make their due date."""

# Python imports
from collections import defaultdict
from datetime import date
from typing import Optional

# Module imports
from plane.db.models import Issue, Module
from plane.utils.module_rollup import module_scope
from plane.utils.project_dashboard import CLOSED_GROUPS

CLOSED_STATUSES = ("completed", "cancelled")
VERDICT_ORDER = ("late", "over_pace", "nothing_delivered")
PACE_DAYS = 30
# a module that started more recently than this is too young to have a pace
YOUNG_DAYS = 7
SHOWN = 10


def module_verdict(
    open_count: int, completed_ages: list, target: date, start: Optional[date], today: date
) -> Optional[tuple]:
    """``(verdict, days)`` of a module at risk, or None.

    ``completed_ages`` are the days since each completed work item was completed. The days are the days late,
    the days over the due date at the current pace, or the length of the window nothing was delivered in.
    """
    if open_count <= 0:
        return None
    if target < today:
        return "late", (today - target).days
    window = PACE_DAYS
    if start is not None:
        running = (today - start).days
        if running < YOUNG_DAYS:
            return None
        window = min(PACE_DAYS, running)
    delivered = sum(1 for age in completed_ages if 0 <= age < window)
    days_left = (target - today).days + 1
    if not delivered:
        return ("nothing_delivered", window) if days_left <= PACE_DAYS else None
    if open_count * window <= delivered * days_left:
        return None
    # rounded up: a part of a day is a day
    return "over_pace", -(-open_count * window // delivered) - days_left


def _order(item: dict) -> tuple:
    verdict = item["verdict"]
    # the worst first; with nothing delivered, the nearest due date first
    within = item["target_date"].toordinal() if verdict == "nothing_delivered" else -item["days"]
    return VERDICT_ORDER.index(verdict), within, item["name"].lower()


def _judge(project, modules: list, today: date, zone) -> list:
    """The modules at risk among the dated open modules of one project."""
    scope = module_scope(project.id, [module.id for module in modules])
    facts = {
        issue_id: (group, completed_at)
        for issue_id, group, completed_at in Issue.issue_objects.filter(
            pk__in=set().union(*scope.values())
        ).values_list("id", "state__group", "completed_at")
    }
    items = []
    for module in modules:
        rows = [facts[issue_id] for issue_id in scope[module.id] if issue_id in facts]
        open_count = sum(1 for group, _ in rows if group not in CLOSED_GROUPS)
        ages = [
            (today - completed_at.astimezone(zone).date()).days
            for group, completed_at in rows
            if group == "completed" and completed_at is not None
        ]
        verdict = module_verdict(open_count, ages, module.target_date, module.start_date, today)
        if verdict:
            items.append(
                {
                    "id": str(module.id),
                    "name": module.name,
                    "project_id": str(project.id),
                    "project_name": project.name,
                    "workspace_slug": project.workspace.slug,
                    "target_date": module.target_date,
                    "open": open_count,
                    "verdict": verdict[0],
                    "days": verdict[1],
                }
            )
    return items


def modules_at_risk(projects: list, todays: dict, zones: dict, joined: set) -> dict:
    """The ten worst modules over the projects, with how many there are and how many could be judged."""
    by_id = {project.id: project for project in projects if project.module_view}
    dated, undated = defaultdict(list), 0
    for module in Module.objects.filter(project_id__in=list(by_id), archived_at__isnull=True).exclude(
        status__in=CLOSED_STATUSES
    ):
        if module.target_date is None:
            undated += 1
        else:
            dated[module.project_id].append(module)

    items = []
    for project_id, modules in dated.items():
        for item in _judge(by_id[project_id], modules, todays[project_id], zones[project_id]):
            items.append({**item, "is_member": project_id in joined})
    items.sort(key=_order)

    return {
        "items": [{**item, "target_date": item["target_date"].isoformat()} for item in items[:SHOWN]],
        "total": len(items),
        "dated": sum(len(modules) for modules in dated.values()),
        "undated": undated,
    }
