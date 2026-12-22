# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The rules of "blocked by".

A relation is an ``IssueRelation`` row with ``relation_type="blocked_by"`` in which
``issue`` is the work item that waits and ``related_issue`` is its blocker.

While a blocker is open, the waiting item cannot enter a started or completed
state. A blocker is open until it is completed, cancelled or deleted.

Every entry point shares these rules: the app API, the external API, and the list
of blocked work items the web app marks.
"""

# Django imports
from django.db.models import Q

# Third Party imports
from rest_framework import serializers

# Module imports
from plane.billing.services.entitlements import task_blocking_rejection
from plane.db.models import IssueRelation, StateGroup
from plane.utils.error_codes import ERROR_CODES

BLOCKED_BY_RELATION_TYPE = "blocked_by"
# The two names a request can use for the same stored relation.
BLOCKING_REQUEST_TYPES = ("blocked_by", "blocking")
# A blocker in one of these groups holds nothing back any more.
RESOLVED_STATE_GROUPS = (StateGroup.COMPLETED, StateGroup.CANCELLED)
# The groups a blocked work item may not enter.
GATED_STATE_GROUPS = (StateGroup.STARTED, StateGroup.COMPLETED)


def open_blocking_relations():
    """Blocking relations whose blocker still holds its waiting item back."""
    return (
        IssueRelation.objects.filter(
            relation_type=BLOCKED_BY_RELATION_TYPE,
            related_issue__deleted_at__isnull=True,
        )
        .exclude(related_issue__state__isnull=True)
        .exclude(related_issue__state__group__in=RESOLVED_STATE_GROUPS)
    )


def get_unresolved_blockers(issue_ids):
    """Map each waiting work item id to the blockers that are still open."""
    issue_ids = [str(issue_id) for issue_id in issue_ids if issue_id]
    if not issue_ids:
        return {}

    relations = (
        open_blocking_relations()
        .filter(issue_id__in=issue_ids)
        .select_related("related_issue", "related_issue__state", "related_issue__project")
        .order_by("related_issue__sequence_id")
    )

    blockers = {}
    for relation in relations:
        blockers.setdefault(str(relation.issue_id), []).append(relation.related_issue)
    return blockers


def blocked_from_group(issue_ids, group, workspace) -> set:
    """Ids of the work items that may not enter ``group`` because a blocker is still open.

    The same rule ``validate_state_transition_allowed`` applies to a manual move. The automatic moves
    (the state rollup and the auto close) write the state without that check, so they ask here instead.
    """
    if group not in GATED_STATE_GROUPS or workspace is None:
        return set()
    if task_blocking_rejection(workspace) is not None:
        return set()
    return set(get_unresolved_blockers(issue_ids).keys())


def validate_state_transition_allowed(issue, target_state):
    """Refuse to start or complete a work item that is still waiting on another."""
    # A work item that is not persisted yet cannot be blocked by anything.
    if issue is None or issue.id is None or target_state is None:
        return
    if target_state.group not in GATED_STATE_GROUPS:
        return
    # Moving inside the group the item is already in starts and finishes nothing.
    if issue.state is not None and issue.state.group == target_state.group:
        return
    if task_blocking_rejection(issue.workspace) is not None:
        return

    blockers = get_unresolved_blockers([issue.id]).get(str(issue.id))
    if not blockers:
        return

    raise serializers.ValidationError(
        {
            "error_code": [ERROR_CODES["ISSUE_BLOCKED_BY_UNRESOLVED"]],
            "state_id": [
                "This work item cannot be started or completed because it is blocked by unresolved work items: "
                + ", ".join(blocker.name for blocker in blockers)
            ],
            "blocked_by": [
                {"id": str(blocker.id), "name": blocker.name, "sequence_id": str(blocker.sequence_id)}
                for blocker in blockers
            ],
        }
    )


def _waits_for(start_id, target_id):
    """Whether ``start_id`` already waits for ``target_id``, directly or through others.

    Finished blockers count too: reopening one would turn the loop into a deadlock.
    """
    seen = {start_id}
    frontier = [start_id]
    while frontier:
        blockers = IssueRelation.objects.filter(
            relation_type=BLOCKED_BY_RELATION_TYPE, issue_id__in=frontier
        ).values_list("related_issue_id", flat=True)
        frontier = []
        for blocker_id in map(str, blockers):
            if blocker_id == target_id:
                return True
            if blocker_id not in seen:
                seen.add(blocker_id)
                frontier.append(blocker_id)
    return False


def _refusal(code, message):
    return {"error": message, "error_code": ERROR_CODES[code]}


def blocking_relation_rejection(issue_id, other_ids, relation_type):
    """Error body for a blocking relation that must not be saved, or None.

    ``relation_type`` is the name used by the request: with "blocked_by" the URL item
    waits for each of ``other_ids``, with "blocking" each of them waits for it.
    """
    if relation_type not in BLOCKING_REQUEST_TYPES:
        return None

    issue_id = str(issue_id)
    for other_id in map(str, other_ids):
        waiting, blocker = (issue_id, other_id) if relation_type == "blocked_by" else (other_id, issue_id)
        if waiting == blocker:
            return _refusal("ISSUE_BLOCKING_SELF", "A work item cannot block itself.")

        existing = IssueRelation.objects.filter(
            Q(issue_id=waiting, related_issue_id=blocker) | Q(issue_id=blocker, related_issue_id=waiting)
        ).first()
        if existing is not None and existing.relation_type == BLOCKED_BY_RELATION_TYPE:
            if str(existing.issue_id) == waiting:
                continue  # already recorded
        elif existing is not None:
            return _refusal(
                "ISSUE_BLOCKING_CONFLICT",
                "These work items already have another relation. Remove it first.",
            )

        if _waits_for(blocker, waiting):
            return _refusal(
                "ISSUE_BLOCKING_LOOP",
                "This would create a loop: the blocker is already waiting for this work item.",
            )
    return None
