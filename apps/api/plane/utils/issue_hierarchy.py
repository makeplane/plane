# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Module imports
from plane.db.models import Issue


def creates_parent_cycle(issue_id, parent_id):
    """Return True if setting ``parent_id`` as the parent of ``issue_id`` would
    create a loop, i.e. the parent is the work item itself or one of its
    descendants.

    Walks up the ancestor chain of ``parent_id``. A ``seen`` set keeps the walk
    finite even if the existing data already contains a loop.
    """
    if issue_id is None or parent_id is None:
        return False

    issue_id = str(issue_id)
    seen = set()
    current = str(parent_id)
    while current and current not in seen:
        if current == issue_id:
            return True
        seen.add(current)
        next_parent = Issue.all_objects.filter(pk=current).values_list("parent_id", flat=True).first()
        current = str(next_parent) if next_parent else None
    return False
