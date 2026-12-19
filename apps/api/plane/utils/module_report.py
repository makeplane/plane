# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Progress of a project's modules for one attribute, read by the Home project report.

Pure functions only: the view gathers the rows, this module does the arithmetic, so the
rules can be tested without a database.

A work item linked to several modules counts once for each of them in those modules' figures,
and once in the project total. Progress is the done share of the attribute value when the
attribute has a value to measure, and the done share of work items otherwise.
"""

from collections import Counter, defaultdict
from decimal import Decimal
from typing import Dict, Iterable, Optional, Set, Tuple

STATE_GROUPS = ("backlog", "unstarted", "started", "completed", "cancelled")
PRIORITIES = ("urgent", "high", "medium", "low", "none")
MODULE_STATUSES = ("backlog", "planned", "in-progress", "paused", "completed", "cancelled")


def progress_percent(done_value: Optional[Decimal], total_value: Optional[Decimal], done: int, total: int) -> int:
    """Whole percent done. Uses the attribute value when there is one, else the work item count."""
    if total_value is not None and total_value > 0:
        return round(float(done_value or 0) / float(total_value) * 100)
    if total > 0:
        return round(done / total * 100)
    return 0


def _metrics(
    issue_ids: Set[str],
    done_ids: Set[str],
    values: Optional[Dict[str, Decimal]],
) -> Dict[str, object]:
    total = len(issue_ids)
    done = len(issue_ids & done_ids)
    if values is None:
        value = None
        done_value = None
    else:
        value = sum((values.get(pk, Decimal(0)) for pk in issue_ids), Decimal(0))
        done_value = sum((values.get(pk, Decimal(0)) for pk in issue_ids & done_ids), Decimal(0))
    return {
        "work_items": total,
        "done_work_items": done,
        "value": None if value is None else float(value),
        "done_value": None if done_value is None else float(done_value),
        "progress": progress_percent(done_value, value, done, total),
    }


def build_module_report(
    modules: Iterable[Dict[str, object]],
    module_issues: Iterable[Tuple[str, str]],
    done_ids: Set[str],
    values: Optional[Dict[str, Decimal]],
) -> Dict[str, object]:
    """Per-module figures, the project figures and the count of modules per status.

    ``modules`` are dicts with ``id``, ``name``, ``level``, ``status`` and ``parent_id``.
    ``module_issues`` are ``(module_id, issue_id)`` pairs of visible work items.
    ``values`` maps a work item to its attribute amount, or is None when the attribute has no value here.
    """
    module_list = list(modules)
    issues_by_module: Dict[str, Set[str]] = defaultdict(set)
    project_issues: Set[str] = set()
    for module_id, issue_id in module_issues:
        issues_by_module[module_id].add(issue_id)
        project_issues.add(issue_id)

    rows = []
    for module in module_list:
        metrics = _metrics(issues_by_module.get(module["id"], set()), done_ids, values)
        rows.append({**module, **metrics})

    status_counts = Counter(module["status"] for module in module_list)
    return {
        "modules": rows,
        "project": _metrics(project_issues, done_ids, values),
        "module_status": {status: status_counts.get(status, 0) for status in MODULE_STATUSES},
    }


def build_work_item_report(rows: Iterable[Tuple[str, Optional[str]]]) -> dict:
    """Figures of the project's work items: counts by state group, and progress by priority.

    ``rows`` is one (state group, priority) pair per work item the user may see. A work item
    without a priority counts as "none". Every state group and every priority is present, so
    the charts keep their shape in a project with few work items.
    """
    status_counts: Counter = Counter()
    total: Counter = Counter()
    done: Counter = Counter()
    for group, priority in rows:
        priority = priority or "none"
        status_counts[group] += 1
        total[priority] += 1
        if group == "completed":
            done[priority] += 1
    return {
        "work_item_status": {group: status_counts.get(group, 0) for group in STATE_GROUPS},
        "work_item_priority": [
            {
                "priority": priority,
                "work_items": total.get(priority, 0),
                "done_work_items": done.get(priority, 0),
                "progress": progress_percent(None, None, done.get(priority, 0), total.get(priority, 0)),
            }
            for priority in PRIORITIES
        ],
    }
