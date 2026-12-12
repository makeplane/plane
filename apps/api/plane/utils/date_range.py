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
# Submitted datetimes are compared against stored ones that were converted to the project timezone,
# so the two can sit up to a day apart for the same calendar date.
TIMEZONE_SLACK_DAYS = 1


def _as_date(value):
    return value.date() if isinstance(value, datetime) else value


def validate_range(data, instance, start_key, end_key):
    """Reject a range longer than MAX_RANGE_DAYS, counting a date the request leaves out from the stored one."""
    if instance is not None and start_key not in data and end_key not in data:
        # An unrelated update must not be blocked by a range stored before the limit existed
        return
    start = data.get(start_key, getattr(instance, start_key, None))
    end = data.get(end_key, getattr(instance, end_key, None))
    if start is None or end is None:
        return
    if (_as_date(end) - _as_date(start)).days > MAX_RANGE_DAYS + TIMEZONE_SLACK_DAYS:
        raise serializers.ValidationError(f"The date range cannot be longer than {MAX_RANGE_DAYS} days")


def clamp_end(start, end):
    """The end date, cut back to MAX_RANGE_DAYS after start (for ranges stored before the limit existed)."""
    start, end = _as_date(start), _as_date(end)
    if (end - start).days <= MAX_RANGE_DAYS:
        # Return early: start + MAX_RANGE_DAYS can overflow near date.max
        return end
    return start + timedelta(days=MAX_RANGE_DAYS)
