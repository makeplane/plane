# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from rest_framework import serializers

from plane.utils.date_range import MAX_RANGE_DAYS, TIMEZONE_SLACK_DAYS, clamp_end, validate_date_order, validate_range


@pytest.mark.unit
class TestClampEnd:
    def test_clamps_long_range(self):
        start = date(2000, 1, 1)
        assert clamp_end(start, date(2000, 1, 5)) == date(2000, 1, 5)
        assert clamp_end(start, date(9999, 1, 1)) == start + timedelta(days=MAX_RANGE_DAYS)

    def test_short_range_near_date_max_does_not_overflow(self):
        assert clamp_end(date(9999, 1, 1), date(9999, 1, 2)) == date(9999, 1, 2)


@pytest.mark.unit
class TestValidateRange:
    def stored(self, days):
        return SimpleNamespace(start_date=date(2000, 1, 1), end_date=date(2000, 1, 1) + timedelta(days=days))

    def test_oversized_range_rejected_on_create(self):
        data = {"start_date": date(2000, 1, 1), "end_date": date(2000, 1, 1) + timedelta(days=MAX_RANGE_DAYS + 5)}
        with pytest.raises(serializers.ValidationError):
            validate_range(data, None, "start_date", "end_date")

    def test_unrelated_update_of_oversized_stored_range_allowed(self):
        validate_range({"name": "x"}, self.stored(MAX_RANGE_DAYS + 500), "start_date", "end_date")

    def test_update_of_one_endpoint_is_checked_against_the_stored_one(self):
        with pytest.raises(serializers.ValidationError):
            validate_range({"end_date": date(2100, 1, 1)}, self.stored(1), "start_date", "end_date")

    def test_timezone_slack_is_allowed(self):
        validate_range(
            {"end_date": date(2000, 1, 1) + timedelta(days=MAX_RANGE_DAYS + TIMEZONE_SLACK_DAYS)},
            self.stored(1),
            "start_date",
            "end_date",
        )


@pytest.mark.unit
class TestValidateDateOrder:
    """A partial update carrying one date is checked against the stored other date."""

    def stored(self):
        return SimpleNamespace(start_date=date(2026, 1, 10), end_date=date(2026, 1, 20))

    @pytest.mark.parametrize(
        "data",
        [
            {"start_date": date(2026, 1, 21)},
            {"end_date": date(2026, 1, 9)},
            {"start_date": date(2026, 1, 21), "end_date": date(2026, 1, 20)},
        ],
    )
    def test_inverted_range_rejected(self, data):
        with pytest.raises(serializers.ValidationError):
            validate_date_order(data, self.stored(), "start_date", "end_date", "Start date cannot exceed end date")

    @pytest.mark.parametrize(
        "data",
        [
            {"start_date": date(2026, 1, 20)},
            {"end_date": date(2026, 1, 10)},
            {"start_date": None},
            {"end_date": None},
            {"start_date": date(2026, 2, 1), "end_date": date(2026, 2, 10)},
        ],
    )
    def test_valid_partial_updates_allowed(self, data):
        validate_date_order(data, self.stored(), "start_date", "end_date", "Start date cannot exceed end date")

    def test_unrelated_update_of_inverted_stored_range_allowed(self):
        stored = SimpleNamespace(start_date=date(2026, 1, 21), end_date=date(2026, 1, 20))
        validate_date_order({"name": "x"}, stored, "start_date", "end_date", "Start date cannot exceed end date")

    def test_create_with_one_date_allowed(self):
        validate_date_order({"start_date": date(2026, 1, 21)}, None, "start_date", "end_date", "msg")

    def test_cycle_datetimes_compared_by_calendar_date(self):
        # Stored cycle end is 23:59 project time; moving the start onto that
        # same calendar day is not an inverted range.
        stored = SimpleNamespace(
            start_date=datetime(2026, 1, 10, 0, 0, tzinfo=timezone.utc),
            end_date=datetime(2026, 1, 20, 23, 59, tzinfo=timezone.utc),
        )
        validate_date_order(
            {"start_date": datetime(2026, 1, 20, 0, 0, tzinfo=timezone.utc)},
            stored,
            "start_date",
            "end_date",
            "Start date cannot exceed end date",
        )
        with pytest.raises(serializers.ValidationError):
            validate_date_order(
                {"start_date": datetime(2026, 1, 21, 0, 0, tzinfo=timezone.utc)},
                stored,
                "start_date",
                "end_date",
                "Start date cannot exceed end date",
            )
