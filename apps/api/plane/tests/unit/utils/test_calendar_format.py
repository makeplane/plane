# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
Tests for plane.utils.calendar_format.

Spec §4.1:
- Persian profile produces a Persian date in the email
- Gregorian profile is byte-identical to today's output
"""

import pytest

from plane.utils.calendar_format import format_activity_datetime, format_date_str


@pytest.mark.unit
class TestFormatActivityDatetime:
    """format_activity_datetime: activity-log timestamp → display string."""

    GREGORIAN_INPUT = "2024-08-22 14:30:00"

    def test_gregorian_output(self):
        result = format_activity_datetime(self.GREGORIAN_INPUT, "gregorian")
        assert result == "22 Aug 2024, 02:30 PM"

    def test_persian_output(self):
        # 2024-08-22 is 1403/06/01 in the Persian calendar
        result = format_activity_datetime(self.GREGORIAN_INPUT, "persian")
        assert "۱۴۰۳" in result
        assert "۰۶" in result
        assert "۰۱" in result
        assert "۱۴:۳۰" in result

    def test_persian_uses_persian_numerals(self):
        result = format_activity_datetime(self.GREGORIAN_INPUT, "persian")
        for ch in result:
            assert ch not in "0123456789", f"ASCII digit found in Persian output: {result!r}"

    def test_unknown_calendar_falls_back_to_gregorian(self):
        """Unknown calendar_system values must not raise — fall back to Gregorian."""
        result = format_activity_datetime(self.GREGORIAN_INPUT, "julian")
        assert "2024" in result or "Aug" in result

    def test_persian_early_year(self):
        # 2024-04-10 is well inside 1403 (month 1, day 21 or 22)
        result = format_activity_datetime("2024-04-10 10:00:00", "persian")
        assert "۱۴۰۳" in result

    def test_persian_previous_year(self):
        # 2023-06-15 is well inside 1402
        result = format_activity_datetime("2023-06-15 10:00:00", "persian")
        assert "۱۴۰۲" in result


@pytest.mark.unit
class TestFormatDateStr:
    """format_date_str: raw ISO date string → display string."""

    def test_gregorian_output(self):
        result = format_date_str("2024-08-22", "gregorian")
        assert result == "22 Aug 2024"

    def test_persian_output(self):
        result = format_date_str("2024-08-22", "persian")
        assert "۱۴۰۳/۰۶/۰۱" == result

    def test_none_returns_empty(self):
        assert format_date_str(None, "gregorian") == ""
        assert format_date_str(None, "persian") == ""

    def test_unparseable_string_returned_unchanged(self):
        result = format_date_str("not-a-date", "gregorian")
        assert result == "not-a-date"

    def test_persian_numerals_only(self):
        result = format_date_str("2024-08-22", "persian")
        for ch in result:
            assert ch not in "0123456789", f"ASCII digit found: {result!r}"


# Gregorian date -> the Hijri (tabular, civil) date the browser's Intl reports for it, sampled over
# 1900-2120. The web adapter (packages/calendar/src/adapters/hijri.ts) and the emails must agree.
HIJRI_REFERENCE = [
    (1900, 1, 1, 1317, 8, 28),
    (1905, 5, 5, 1323, 2, 29),
    (1910, 9, 6, 1328, 9, 1),
    (1916, 1, 8, 1334, 3, 2),
    (1921, 5, 11, 1339, 9, 3),
    (1926, 9, 12, 1345, 3, 4),
    (1932, 1, 14, 1350, 9, 5),
    (1937, 5, 17, 1356, 3, 6),
    (1942, 9, 18, 1361, 9, 7),
    (1948, 1, 20, 1367, 3, 8),
    (1953, 5, 23, 1372, 9, 9),
    (1958, 9, 24, 1378, 3, 10),
    (1964, 1, 26, 1383, 9, 11),
    (1969, 5, 29, 1389, 3, 12),
    (1974, 9, 30, 1394, 9, 13),
    (1980, 2, 1, 1400, 3, 14),
    (1985, 6, 4, 1405, 9, 15),
    (1990, 10, 6, 1411, 3, 16),
    (1996, 2, 7, 1416, 9, 17),
    (2001, 6, 10, 1422, 3, 18),
    (2006, 10, 12, 1427, 9, 19),
    (2012, 2, 13, 1433, 3, 20),
    (2017, 6, 16, 1438, 9, 21),
    (2022, 10, 18, 1444, 3, 22),
    (2028, 2, 19, 1449, 9, 23),
    (2033, 6, 22, 1455, 3, 24),
    (2038, 10, 24, 1460, 9, 25),
    (2044, 2, 25, 1466, 3, 26),
    (2049, 6, 28, 1471, 9, 27),
    (2054, 10, 30, 1477, 3, 28),
    (2060, 3, 2, 1482, 9, 29),
    (2065, 7, 4, 1488, 3, 30),
    (2070, 11, 5, 1493, 10, 1),
    (2076, 3, 8, 1499, 4, 2),
    (2081, 7, 10, 1504, 10, 3),
    (2086, 11, 11, 1510, 4, 4),
    (2092, 3, 14, 1515, 10, 5),
    (2097, 7, 16, 1521, 4, 6),
    (2102, 11, 18, 1526, 10, 7),
    (2108, 3, 21, 1532, 4, 8),
    (2113, 7, 23, 1537, 10, 9),
    (2118, 11, 24, 1543, 4, 10),
]

ARABIC_INDIC = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


@pytest.mark.unit
class TestHijri:
    """The Hijri calendar renders the same day the web calendar does, in Arabic-Indic digits."""

    GREGORIAN_INPUT = "2024-08-22 14:30:00"

    def test_activity_datetime(self):
        # 2024-08-22 is 16 Safar 1446
        assert format_activity_datetime(self.GREGORIAN_INPUT, "hijri") == "١٤٤٦/٠٢/١٦، ١٤:٣٠"

    def test_date_str(self):
        assert format_date_str("2024-08-22", "hijri") == "١٤٤٦/٠٢/١٦"
        assert format_date_str("2024-07-08", "hijri") == "١٤٤٦/٠١/٠١"
        # Saturday 9 Rajab 1448, as the Iranian calendars print it
        assert format_date_str("2026-12-19", "hijri") == "١٤٤٨/٠٧/٠٩"

    def test_uses_arabic_indic_numerals(self):
        for result in (
            format_activity_datetime(self.GREGORIAN_INPUT, "hijri"),
            format_date_str("2024-08-22", "hijri"),
        ):
            assert not any(ch in "0123456789۰۱۲۳۴۵۶۷۸۹" for ch in result), result

    @pytest.mark.parametrize("year, month, day, h_year, h_month, h_day", HIJRI_REFERENCE)
    def test_matches_the_browser_calendar(self, year, month, day, h_year, h_month, h_day):
        expected = f"{h_year}/{h_month:02d}/{h_day:02d}".translate(ARABIC_INDIC)
        assert format_date_str(f"{year:04d}-{month:02d}-{day:02d}", "hijri") == expected

    def test_an_unparseable_date_comes_back_unchanged(self):
        assert format_date_str("soon", "hijri") == "soon"
