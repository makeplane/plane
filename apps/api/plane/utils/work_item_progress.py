# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Progress rating of a work item: 0 (not rated) or 20, 40, 60, 80, 100."""

from django.core.exceptions import ValidationError

PROGRESS_STEP = 20
PROGRESS_VALUES = tuple(range(0, 101, PROGRESS_STEP))
PROGRESS_CHOICES = [(value, f"{value}%") for value in PROGRESS_VALUES]

SUB_WORK_ITEM_PROGRESS_MESSAGE = "Progress can only be set on work items, not on sub-work items"


def validate_work_item_progress(value):
    """Model validator: only 0-100 in steps of 20 are allowed."""
    if value not in PROGRESS_VALUES:
        raise ValidationError(
            "Progress must be one of %(allowed)s",
            params={"allowed": ", ".join(str(v) for v in PROGRESS_VALUES)},
            code="invalid_progress",
        )


def progress_rejection_for_sub_work_item(progress, parent_id):
    """Error message when a sub-work item (one with a parent) carries a progress rating, else None."""
    if progress and parent_id is not None:
        return SUB_WORK_ITEM_PROGRESS_MESSAGE
    return None
