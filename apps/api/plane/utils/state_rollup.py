"""Pure rules for state rollup. No database access."""

DONE_GROUPS: frozenset[str] = frozenset({"completed"})

_IGNORED_GROUPS = frozenset({"cancelled", "triage"})
_OPEN_RANK = {"backlog": 0, "unstarted": 1, "started": 2}


def issue_target(child_groups: list[str], current_group: str) -> str | None:
    """Return the state group the parent should move to, or None to leave it."""
    children = [g for g in child_groups if g not in _IGNORED_GROUPS]
    if not children:
        return None
    if current_group in _IGNORED_GROUPS:
        return None

    current_done = current_group in DONE_GROUPS
    open_children = [g for g in children if g not in DONE_GROUPS]

    if not open_children:
        return None if current_done else "completed"

    if current_done:
        return "started" if "started" in open_children else "unstarted"

    best = max(open_children, key=lambda g: _OPEN_RANK.get(g, -1))
    if _OPEN_RANK.get(best, -1) > _OPEN_RANK.get(current_group, -1):
        return best
    return None


def module_target(child_done: list[bool], current_status: str) -> str | None:
    """Return the status the module should move to, or None to leave it."""
    if not child_done:
        return None
    if all(child_done):
        return None if current_status == "completed" else "completed"
    if current_status == "completed":
        return "in-progress"
    return None
