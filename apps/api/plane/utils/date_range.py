# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Bound the date ranges of cycles and modules.

Charts build one entry per day between the start and end dates, so an unbounded range lets one
member tie up an API worker.
"""

from datetime import datetime, timedelta

from rest_framework import serializers

MAX_RANGE_DAYS = 3660  # about ten years


def _as_date(value):
    return value.date() if isinstance(value, datetime) else value


def validate_range(data, instance, start_key, end_key):
    """Reject a range longer than MAX_RANGE_DAYS, counting a date the request leaves out from the stored one."""
    start = data.get(start_key, getattr(instance, start_key, None))
    end = data.get(end_key, getattr(instance, end_key, None))
    if start is not None and end is not None and (_as_date(end) - _as_date(start)).days > MAX_RANGE_DAYS:
        raise serializers.ValidationError(f"The date range cannot be longer than {MAX_RANGE_DAYS} days")


def clamp_end(start, end):
    """The end date, cut back to MAX_RANGE_DAYS after start (for ranges stored before the limit existed)."""
    limit = _as_date(start) + timedelta(days=MAX_RANGE_DAYS)
    return min(_as_date(end), limit)
