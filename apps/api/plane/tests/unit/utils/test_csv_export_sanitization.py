# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import csv
from io import StringIO

import pytest

from plane.utils.porters.formatters import CSVFormatter


def _read_rows(content):
    return list(csv.reader(StringIO(content)))


@pytest.mark.unit
class TestPorterCSVFormatterSanitization:
    """CSV exports must not emit formula-triggering values, including in header rows."""

    def test_data_values_are_sanitized(self):
        content = CSVFormatter().encode([{"name": "=1+2"}])
        rows = _read_rows(content)
        assert rows[1][0] == "'=1+2"

    def test_prettified_headers_are_sanitized(self):
        content = CSVFormatter().encode([{"=evil_header": "value"}])
        rows = _read_rows(content)
        assert rows[0][0] == "'=Evil Header"

    def test_raw_headers_are_sanitized(self):
        content = CSVFormatter(prettify_headers=False).encode([{"=evil": "value"}])
        rows = _read_rows(content)
        assert rows[0][0] == "'=evil"

    def test_data_values_with_leading_whitespace_are_sanitized(self):
        content = CSVFormatter().encode([{"name": " =1+2"}, {"name": "  +1+2"}, {"name": "\t@SUM(A1:A2)"}])
        rows = _read_rows(content)
        assert rows[1][0] == "' =1+2"
        assert rows[2][0] == "'  +1+2"
        assert rows[3][0] == "'\t@SUM(A1:A2)"

    def test_full_width_formula_triggers_are_sanitized(self):
        content = CSVFormatter().encode([{"name": "＝1+2"}])
        rows = _read_rows(content)
        assert rows[1][0] == "'＝1+2"

    def test_leading_tab_cr_and_lf_are_sanitized(self):
        content = CSVFormatter().encode([{"name": "\tfoo"}, {"name": "\rfoo"}, {"name": "\nfoo"}])
        rows = _read_rows(content)
        assert rows[1][0] == "'\tfoo"
        assert rows[2][0] == "'\rfoo"
        assert rows[3][0] == "'\nfoo"

    def test_plain_values_with_leading_whitespace_are_kept(self):
        content = CSVFormatter().encode([{"name": " hello"}, {"name": "   "}])
        rows = _read_rows(content)
        assert rows[1][0] == " hello"
        assert rows[2][0] == "   "

    def test_long_value_at_xlsx_limit_keeps_prefix_and_full_value(self):
        # CSV has no cell length limit, so nothing is given up here.
        value = " =" + "a" * 32764 + "Z"
        content = CSVFormatter().encode([{"name": value}])
        rows = _read_rows(content)
        assert rows[1][0] == "'" + value
