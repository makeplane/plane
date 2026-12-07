# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""elige quién toma un ticket: quien mejor coincide en habilidades y tiene menos carga."""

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


def ref_id(value: object) -> str:
    """plane a veces manda solo el id y a veces el objeto entero."""
    return str(value.get("id") if isinstance(value, dict) else value)


def count_open_by_assignee(work_items: list[dict], state_groups: dict[str, str]) -> Counter[str]:
    """cuenta los tickets sin terminar de cada persona, por id."""
    counts: Counter[str] = Counter()
    for item in work_items:
        if state_groups.get(ref_id(item.get("state")), "backlog") not in OPEN_GROUPS:
            continue
        for assignee in item.get("assignees") or []:
            counts[ref_id(assignee)] += 1
    return counts


# elige a quién darle el ticket: que tenga las habilidades, que llegue a la dificultad y que tenga menos abiertos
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
    # primero más habilidades buscadas, después menos tickets abiertos y después el orden de la config
    candidates.sort(key=lambda c: (-c.skill_matches, c.open_count))
    return candidates[0]
