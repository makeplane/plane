# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Calendar-aware date formatting for server-generated content (emails).

All storage stays Gregorian. This module converts only for display: the
`activity_time` timestamp shown in issue-update emails, and raw ISO date
strings (like "2024-08-22") shown as due-date changes.

`jdatetime` is the only place Persian calendar logic lives in Python. The Hijri calendar is the
tabular ("civil") one, a pure rule that matches the web calendar (packages/calendar/src/adapters/hijri.ts).
"""

from datetime import date, datetime


def _to_persian_numerals(s: str) -> str:
    table = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
    return s.translate(table)


# Julian day number of 1 Muharram 1 AH in the tabular (civil) calendar, a Friday.
_HIJRI_EPOCH_JDN = 1948440


def _hijri_to_jdn(year: int, month: int, day: int) -> int:
    # ceil(29.5 * (month - 1)) is the days before the month; 11 leap years fall in every 30.
    return day + (59 * (month - 1) + 1) // 2 + (year - 1) * 354 + (3 + 11 * year) // 30 + _HIJRI_EPOCH_JDN - 1


def _gregorian_to_hijri(d: date) -> tuple[int, int, int]:
    """Gregorian date -> (year, month, day) in the tabular Hijri calendar."""
    jdn = d.toordinal() + 1721425
    year = (30 * (jdn - _HIJRI_EPOCH_JDN) + 10646) // 10631
    month = min(12, -((-(2 * (jdn - 29 - _hijri_to_jdn(year, 1, 1)))) // 59) + 1)
    return year, month, jdn - _hijri_to_jdn(year, month, 1) + 1


def _to_arabic_numerals(s: str) -> str:
    return s.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))


def format_activity_datetime(dt_str: str, calendar_system: str) -> str:
    """
    Format a "%Y-%m-%d %H:%M:%S" datetime string for display in emails.

    Gregorian: "Aug 22, 2024, 02:30 PM"
    Persian:   "۱۴۰۳/۰۶/۰۱، ۱۴:۳۰"
    Hijri:     "١٤٤٦/٠٢/١٦، ١٤:٣٠" (Arabic-Indic digits)
    """
    dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S")
    if calendar_system == "hijri":
        year, month, day = _gregorian_to_hijri(dt.date())
        return _to_arabic_numerals(f"{year}/{month:02d}/{day:02d}، {dt.hour:02d}:{dt.minute:02d}")
    if calendar_system == "persian":
        import jdatetime  # local import — only pulled when the user needs Persian

        jdt = jdatetime.datetime.fromgregorian(datetime=dt)
        date_part = f"{jdt.year}/{jdt.month:02d}/{jdt.day:02d}"
        time_part = f"{jdt.hour:02d}:{jdt.minute:02d}"
        return _to_persian_numerals(f"{date_part}، {time_part}")
    return dt.strftime("%-d %b %Y, %I:%M %p")


def format_date_str(date_str: str | None, calendar_system: str) -> str:
    """
    Format a raw ISO date string ("2024-08-22") for display in emails.

    Gregorian: "Aug 22, 2024"
    Persian:   "۱۴۰۳/۰۶/۰۱"
    Hijri:     "١٤٤٦/٠٢/١٦" (Arabic-Indic digits)
    Returns the original string unchanged if it cannot be parsed.
    """
    if not date_str:
        return date_str or ""
    try:
        d = date.fromisoformat(date_str)
    except ValueError:
        return date_str
    if calendar_system == "hijri":
        year, month, day = _gregorian_to_hijri(d)
        return _to_arabic_numerals(f"{year}/{month:02d}/{day:02d}")
    if calendar_system == "persian":
        import jdatetime

        jd = jdatetime.date.fromgregorian(date=d)
        return _to_persian_numerals(f"{jd.year}/{jd.month:02d}/{jd.day:02d}")
    return d.strftime("%-d %b %Y")
