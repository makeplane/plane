# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The revenue chart of the billing dashboard: which days it covers and how they are grouped."""

from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import jdatetime

# Iran has not changed its clocks since 2022
TEHRAN = timezone(timedelta(hours=3, minutes=30))

PERSIAN_MONTH_NAMES = [
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
]

DAY_RANGES = {"week": 7, "month": 30}
MONTH_RANGES = {"3m": 3, "6m": 6}
# a custom range longer than this is grouped by month
MAX_DAILY_DAYS = 62
MAX_RANGE_DAYS = 731


@dataclass(frozen=True)
class Bucket:
    start: date
    end: date  # first day after the bucket
    label: str


@dataclass(frozen=True)
class Trend:
    unit: str  # "day" or "month"
    buckets: list


def _day_buckets(first: date, last: date) -> list:
    buckets = []
    day = first
    while day <= last:
        persian = jdatetime.date.fromgregorian(date=day)
        label = f"{persian.day} {PERSIAN_MONTH_NAMES[persian.month - 1]}"
        buckets.append(Bucket(day, day + timedelta(days=1), label))
        day += timedelta(days=1)
    return buckets


def _month_start(year: int, month: int) -> date:
    return jdatetime.date(year, month, 1).togregorian()


def _month_buckets(first: date, last: date) -> list:
    """One bucket per Persian month, the first and last one cut to the asked days."""
    persian = jdatetime.date.fromgregorian(date=first)
    year, month = persian.year, persian.month
    buckets = []
    while _month_start(year, month) <= last:
        following = (year + 1, 1) if month == 12 else (year, month + 1)
        start = max(_month_start(year, month), first)
        end = min(_month_start(*following), last + timedelta(days=1))
        buckets.append(Bucket(start, end, f"{PERSIAN_MONTH_NAMES[month - 1]} {year}"))
        year, month = following
    return buckets


def _last_months(count: int, today: date) -> Trend:
    """The running Persian month and the ones before it, ``count`` in all."""
    persian = jdatetime.date.fromgregorian(date=today)
    months_back = persian.year * 12 + persian.month - count
    first = _month_start(months_back // 12, months_back % 12 + 1)
    return Trend("month", _month_buckets(first, today))


def _custom(start: str, end: str) -> Trend:
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except (TypeError, ValueError) as error:
        raise ValueError("Give both from and to as YYYY-MM-DD.") from error
    if first > last:
        raise ValueError("from must not be after to.")
    if (last - first).days >= MAX_RANGE_DAYS:
        raise ValueError("The range must be two years or less.")
    if (last - first).days < MAX_DAILY_DAYS:
        return Trend("day", _day_buckets(first, last))
    return Trend("month", _month_buckets(first, last))


def resolve_trend(params, today: date) -> Trend:
    """Turn the query parameters into the buckets to draw. Raises ValueError on a bad choice."""
    if params.get("from") or params.get("to"):
        return _custom(params.get("from"), params.get("to"))

    chosen = params.get("range")
    if chosen in DAY_RANGES:
        return Trend("day", _day_buckets(today - timedelta(days=DAY_RANGES[chosen] - 1), today))
    if chosen in MONTH_RANGES:
        return _last_months(MONTH_RANGES[chosen], today)
    if chosen:
        raise ValueError("range must be one of week, month, 3m, 6m.")

    try:
        months = max(1, min(int(params.get("months", 6)), 24))
    except (TypeError, ValueError):
        months = 6
    return _last_months(months, today)


def window(trend: Trend) -> tuple:
    """The instants the trend covers: from its first day up to, not including, the day after its last."""
    midnight = datetime.min.time()
    return (
        datetime.combine(trend.buckets[0].start, midnight, tzinfo=TEHRAN),
        datetime.combine(trend.buckets[-1].end, midnight, tzinfo=TEHRAN),
    )


def fill_trend(trend: Trend, payments) -> list:
    """Add up ``(paid_at, amount)`` pairs into the trend's buckets, by the day they fall on in Tehran."""
    starts = [bucket.start for bucket in trend.buckets]
    totals = [[0, 0] for _ in trend.buckets]
    for paid_at, amount in payments:
        day = paid_at.astimezone(TEHRAN).date()
        index = bisect_right(starts, day) - 1
        if index < 0 or day >= trend.buckets[index].end:
            continue
        totals[index][0] += amount or 0
        totals[index][1] += 1
    return [
        {"date": bucket.start.isoformat(), "label": bucket.label, "revenue": revenue, "count": count}
        for bucket, (revenue, count) in zip(trend.buckets, totals)
    ]
