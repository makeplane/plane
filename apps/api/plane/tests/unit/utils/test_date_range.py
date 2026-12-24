# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone as django_timezone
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

    def test_both_datetimes_same_day_inverted_rejected(self):
        # Both submitted: raw instants are compared, as before this helper,
        # so a start later than the end on one calendar day still fails.
        with pytest.raises(serializers.ValidationError):
            validate_date_order(
                {
                    "start_date": datetime(2026, 1, 20, 12, 0, tzinfo=timezone.utc),
                    "end_date": datetime(2026, 1, 20, 11, 0, tzinfo=timezone.utc),
                },
                None,
                "start_date",
                "end_date",
                "Start date cannot exceed end date",
            )
        validate_date_order(
            {
                "start_date": datetime(2026, 1, 20, 11, 0, tzinfo=timezone.utc),
                "end_date": datetime(2026, 1, 20, 12, 0, tzinfo=timezone.utc),
            },
            None,
            "start_date",
            "end_date",
            "Start date cannot exceed end date",
        )

    def test_partial_update_aligns_stored_datetime_to_active_timezone(self):
        # Stored cycle start is 2026-01-10 00:00 Asia/Kolkata, persisted as
        # 2026-01-09 18:30 UTC. An end submitted as 2026-01-09 23:59 in the
        # requester's timezone is before that start and must be rejected,
        # even though both share the UTC calendar date 2026-01-09.
        kolkata = ZoneInfo("Asia/Kolkata")
        stored = SimpleNamespace(
            start_date=datetime(2026, 1, 9, 18, 30, tzinfo=timezone.utc),
            end_date=datetime(2026, 1, 20, 18, 29, tzinfo=timezone.utc),
        )
        with django_timezone.override(kolkata):
            with pytest.raises(serializers.ValidationError):
                validate_date_order(
                    {"end_date": datetime(2026, 1, 9, 23, 59, tzinfo=kolkata)},
                    stored,
                    "start_date",
                    "end_date",
                    "Start date cannot exceed end date",
                )
            # Moving the start onto the stored end's calendar day
            # (2026-01-20 in Asia/Kolkata) stays valid.
            validate_date_order(
                {"start_date": datetime(2026, 1, 20, 0, 0, tzinfo=kolkata)},
                stored,
                "start_date",
                "end_date",
                "Start date cannot exceed end date",
            )
