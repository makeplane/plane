# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Module imports
from plane.db.models import Issue


def ancestor_ids(issue_id):
    """Return the IDs of ``issue_id`` and all of its ancestors, as strings.

    A ``seen`` set keeps the walk finite even if the existing data already
    contains a loop.
    """
    seen = set()
    current = str(issue_id) if issue_id else None
    while current and current not in seen:
        seen.add(current)
        next_parent = Issue.all_objects.filter(pk=current).values_list("parent_id", flat=True).first()
        current = str(next_parent) if next_parent else None
    return seen


def creates_parent_cycle(issue_id, parent_id):
    """Return True if setting ``parent_id`` as the parent of ``issue_id`` would
    create a loop, i.e. the parent is the work item itself or one of its
    descendants.
    """
    if issue_id is None or parent_id is None:
        return False
    return str(issue_id) in ancestor_ids(parent_id)
