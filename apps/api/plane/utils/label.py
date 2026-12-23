# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db.models import F, FilteredRelation, Q


def current_label_fields():
    """Annotations with the name, color and id of each label a work item has now.

    Every label edit soft-deletes the work item's IssueLabel rows and creates new ones, and the
    ``labels`` relation joins the deleted rows too. The condition sits on the join, not in a
    filter, so a work item whose labels were all removed stays in the result without a label.
    """
    return {
        "current_label": FilteredRelation("label_issue", condition=Q(label_issue__deleted_at__isnull=True)),
        "label_name": F("current_label__label__name"),
        "color": F("current_label__label__color"),
        "label_id": F("current_label__label__id"),
    }
