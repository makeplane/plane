# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import date, datetime, timedelta, timezone

import pytest

from plane.billing.services.revenue_trend import fill_trend, resolve_trend

# 2 Dey 1405
TODAY = date(2026, 12, 23)


@pytest.mark.unit
class TestRevenueTrend:
    def test_week_is_the_last_seven_days(self):
        trend = resolve_trend({"range": "week"}, TODAY)

        assert trend.unit == "day"
        assert [bucket.start for bucket in trend.buckets] == [date(2026, 12, 17) + timedelta(days=i) for i in range(7)]
        assert trend.buckets[-1].label == "2 دی"

    def test_month_is_the_last_thirty_days(self):
        trend = resolve_trend({"range": "month"}, TODAY)

        assert trend.unit == "day"
        assert len(trend.buckets) == 30
        assert trend.buckets[-1].start == TODAY

    def test_three_and_six_months_are_persian_months(self):
        three = resolve_trend({"range": "3m"}, TODAY)
        six = resolve_trend({"range": "6m"}, TODAY)

        assert three.unit == "month"
        assert [bucket.label for bucket in three.buckets] == ["آبان 1405", "آذر 1405", "دی 1405"]
        assert three.buckets[0].start == date(2026, 10, 23)
        assert [bucket.label for bucket in six.buckets][:2] == ["مرداد 1405", "شهریور 1405"]
        assert len(six.buckets) == 6

    def test_no_choice_means_six_months_and_months_still_works(self):
        assert len(resolve_trend({}, TODAY).buckets) == 6
        assert len(resolve_trend({"months": "12"}, TODAY).buckets) == 12

    def test_short_custom_range_is_daily(self):
        trend = resolve_trend({"from": "2026-12-01", "to": "2026-12-10"}, TODAY)

        assert trend.unit == "day"
        assert [bucket.start.day for bucket in trend.buckets] == list(range(1, 11))

    def test_long_custom_range_is_monthly_and_keeps_to_the_chosen_days(self):
        trend = resolve_trend({"from": "2026-09-01", "to": "2026-12-10"}, TODAY)

        assert trend.unit == "month"
        assert trend.buckets[0].start == date(2026, 9, 1)
        assert trend.buckets[-1].end == date(2026, 12, 11)
        assert all(a.end == b.start for a, b in zip(trend.buckets, trend.buckets[1:]))

    @pytest.mark.parametrize(
        "params",
        [
            {"range": "year"},
            {"from": "2026-12-01"},
            {"from": "yesterday", "to": "today"},
            {"from": "2026-12-10", "to": "2026-12-01"},
            {"from": "2020-01-01", "to": "2026-01-01"},
        ],
    )
    def test_refuses_a_range_it_cannot_show(self, params):
        with pytest.raises(ValueError):
            resolve_trend(params, TODAY)

    def test_payments_count_on_the_tehran_day(self):
        trend = resolve_trend({"range": "week"}, TODAY)
        # 00:30 on 23 December in Tehran, still 22 December in UTC
        rows = [
            (datetime(2026, 12, 22, 21, 0, tzinfo=timezone.utc), 700),
            (datetime(2026, 12, 23, 8, 0, tzinfo=timezone.utc), 300),
            (datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc), 999),
        ]

        points = fill_trend(trend, rows)

        assert points[-1] == {"date": "2026-12-23", "label": "2 دی", "revenue": 1000, "count": 2}
        assert sum(point["revenue"] for point in points) == 1000
