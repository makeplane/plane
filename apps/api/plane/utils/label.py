# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Module imports
from plane.db.models import Label


def creates_label_cycle(label_id, parent):
    """Return True if setting ``parent`` as the parent of ``label_id`` would
    make the label its own parent or its own ancestor.

    Walks up the ancestry of ``parent``, one parent id at a time, and stops at
    the top of the tree. A visited set guards against loops that already exist
    in the data, so the walk always ends. Soft-deleted labels are included,
    because their stored ``parent`` links still form part of the tree.
    """
    if label_id is None or parent is None:
        return False

    current_id = parent.pk
    visited = set()
    while current_id is not None and current_id not in visited:
        if current_id == label_id:
            return True
        visited.add(current_id)
        current_id = Label.all_objects.filter(pk=current_id).values_list("parent_id", flat=True).first()
    return False
