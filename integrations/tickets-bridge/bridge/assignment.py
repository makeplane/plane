# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Pick who should take a ticket: the best skill match with the lightest load."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .config import Team
from .keywords import normalize

OPEN_GROUPS = {"backlog", "unstarted", "started", "triage"}


@dataclass
class Candidate:
    user_id: str
    email: str
    open_count: int
    skill_matches: int


def count_open_by_assignee(work_items: list[dict], state_groups: dict[str, str]) -> Counter[str]:
    """Count unfinished tickets per assignee id."""
    counts: Counter[str] = Counter()
    for item in work_items:
        state = item.get("state")
        state_id = state.get("id") if isinstance(state, dict) else state
        if state_groups.get(str(state_id), "backlog") not in OPEN_GROUPS:
            continue
        for assignee in item.get("assignees") or []:
            counts[str(assignee.get("id") if isinstance(assignee, dict) else assignee)] += 1
    return counts


def pick_assignee(
    team: Team,
    skills: list[str],
    user_ids_by_email: dict[str, str],
    open_counts: Counter[str],
    difficulty: int | None = None,
) -> Candidate | None:
    wanted = {normalize(s) for s in skills}
    candidates: list[Candidate] = []
    for member in team.members:
        user_id = user_ids_by_email.get(member.email.lower())
        if not user_id:
            continue
        open_count = open_counts.get(user_id, 0)
        if open_count >= member.max_open:
            continue
        if difficulty is not None and difficulty > member.max_difficulty:
            continue
        matches = len(wanted & {normalize(s) for s in member.skills})
        candidates.append(Candidate(user_id, member.email, open_count, matches))
    if not candidates:
        return None
    # More matching skills first, then fewer open tickets, then config order (stable sort).
    candidates.sort(key=lambda c: (-c.skill_matches, c.open_count))
    return candidates[0]
