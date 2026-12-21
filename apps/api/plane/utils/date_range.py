# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Bound the date ranges of cycles and modules.

Charts build one entry per day between the start and end dates, so an unbounded range lets one
member tie up an API worker.
"""

from datetime import datetime, timedelta

from django.utils import timezone
from rest_framework import serializers

MAX_RANGE_DAYS = 3660  # about ten years
# Submitted datetimes are compared against stored ones that were converted to the project timezone,
# so the two can sit up to a day apart for the same calendar date.
TIMEZONE_SLACK_DAYS = 1


def _as_date(value):
    if isinstance(value, datetime):
        # Align aware datetimes to the active timezone before taking the
        # calendar date: submitted cycle dates are parsed in the requester's
        # timezone while stored ones can carry UTC, so extracting dates
        # without aligning compares different calendar days.
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        return value.date()
    return value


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


def validate_date_order(data, instance, start_key, end_key, message):
    """Reject a start after the end, counting a date the request leaves out from the stored one.

    A partial update carrying only one date must still be checked against the
    other stored date; checking only when both are submitted lets a PATCH
    persist an inverted range. An unrelated update is not blocked by a range
    stored before this check existed, mirroring validate_range.
    """
    if instance is not None and start_key not in data and end_key not in data:
        return
    start = data.get(start_key, getattr(instance, start_key, None))
    end = data.get(end_key, getattr(instance, end_key, None))
    if start is None or end is None:
        return
    if start_key in data and end_key in data:
        # Both submitted: compare the raw values, as the serializers did
        # before, so a same-day start instant after the end instant is
        # still rejected. Calendar dates are only for partial updates,
        # where the stored endpoint is a converted boundary datetime.
        if start > end:
            raise serializers.ValidationError(message)
        return
    if _as_date(start) > _as_date(end):
        raise serializers.ValidationError(message)


def clamp_end(start, end):
    """The end date, cut back to MAX_RANGE_DAYS after start (for ranges stored before the limit existed)."""
    start, end = _as_date(start), _as_date(end)
    if (end - start).days <= MAX_RANGE_DAYS:
        # Return early: start + MAX_RANGE_DAYS can overflow near date.max
        return end
    return start + timedelta(days=MAX_RANGE_DAYS)
