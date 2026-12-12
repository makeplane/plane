# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from rest_framework import serializers

from plane.utils.date_range import MAX_RANGE_DAYS, TIMEZONE_SLACK_DAYS, clamp_end, validate_range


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
