# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from io import BytesIO

import pytest
from openpyxl import Workbook, load_workbook

from plane.utils.csv_utils import append_sanitized_xlsx_row
from plane.utils.exporters.formatters import XLSXFormatter as SchemaXLSXFormatter
from plane.utils.porters.formatters import XLSXFormatter as PorterXLSXFormatter

# Characters that trigger formula evaluation in spreadsheet applications.
# See: https://owasp.org/www-community/attacks/CSV_Injection
FORMULA_TRIGGERS = ["=", "+", "-", "@", "\t", "\r", "\n"]

HYPERLINK_PAYLOAD = '=HYPERLINK("https://example.com/poc","click")'


def _load_cells(xlsx_bytes):
    """Load XLSX bytes and return the active worksheet's cells (formulas not evaluated)."""
    wb = load_workbook(filename=BytesIO(xlsx_bytes))
    return wb.active


@pytest.mark.unit
class TestPorterXLSXFormatterSanitization:
    """XLSX issue exports must not store user-controlled values as formula cells."""

    def test_formula_payload_is_stored_as_text(self):
        content = PorterXLSXFormatter().encode([{"name": HYPERLINK_PAYLOAD}])
        ws = _load_cells(content)
        cell = ws.cell(row=2, column=1)
        assert cell.data_type != "f"
        assert cell.value == "'" + HYPERLINK_PAYLOAD

    @pytest.mark.parametrize("trigger", FORMULA_TRIGGERS)
    def test_all_formula_trigger_characters_are_escaped(self, trigger):
        payload = trigger + "1+2"
        content = PorterXLSXFormatter().encode([{"name": payload}])
        ws = _load_cells(content)
        cell = ws.cell(row=2, column=1)
        assert cell.data_type != "f"
        assert cell.value == "'" + payload

    def test_safe_string_is_unchanged(self):
        content = PorterXLSXFormatter().encode([{"name": "Fix login bug"}])
        ws = _load_cells(content)
        assert ws.cell(row=2, column=1).value == "Fix login bug"

    def test_non_string_values_are_preserved(self):
        content = PorterXLSXFormatter().encode([{"estimate": 5}])
        ws = _load_cells(content)
        cell = ws.cell(row=2, column=1)
        assert cell.value == 5
        assert cell.data_type == "n"

    def test_list_value_joining_to_formula_is_escaped(self):
        content = PorterXLSXFormatter().encode([{"labels": ["=cmd", "bug"]}])
        ws = _load_cells(content)
        cell = ws.cell(row=2, column=1)
        assert cell.data_type != "f"
        assert cell.value == "'=cmd, bug"

    def test_headers_are_sanitized(self):
        content = PorterXLSXFormatter().encode([{"=evil_header": "value"}])
        ws = _load_cells(content)
        header = ws.cell(row=1, column=1)
        assert header.data_type != "f"
        assert header.value == "'=Evil Header"


class _FakeField:
    def __init__(self, label=None):
        self.label = label


class _FakeSchema:
    _declared_fields = {
        "name": _FakeField("Name"),
        "estimate": _FakeField("=Estimate"),
    }


@pytest.mark.unit
class TestSchemaXLSXFormatterSanitization:
    """Schema-based XLSX exports must not store user-controlled values as formula cells."""

    def test_formula_payload_is_stored_as_text(self):
        _, content = SchemaXLSXFormatter().format("export", [{"name": HYPERLINK_PAYLOAD, "estimate": 5}], _FakeSchema)
        ws = _load_cells(content)
        cell = ws.cell(row=2, column=1)
        assert cell.data_type != "f"
        assert cell.value == "'" + HYPERLINK_PAYLOAD

    @pytest.mark.parametrize("trigger", FORMULA_TRIGGERS)
    def test_all_formula_trigger_characters_are_escaped(self, trigger):
        payload = trigger + "1+2"
        _, content = SchemaXLSXFormatter().format("export", [{"name": payload, "estimate": 5}], _FakeSchema)
        ws = _load_cells(content)
        cell = ws.cell(row=2, column=1)
        assert cell.data_type != "f"
        assert cell.value == "'" + payload

    def test_safe_string_is_unchanged(self):
        _, content = SchemaXLSXFormatter().format("export", [{"name": "Fix login bug", "estimate": 5}], _FakeSchema)
        ws = _load_cells(content)
        assert ws.cell(row=2, column=1).value == "Fix login bug"

    def test_headers_are_sanitized(self):
        _, content = SchemaXLSXFormatter().format("export", [{"name": "ok", "estimate": 5}], _FakeSchema)
        ws = _load_cells(content)
        header = ws.cell(row=1, column=2)
        assert header.data_type != "f"
        assert header.value == "'=Estimate"


@pytest.mark.unit
class TestXLSXCellLengthLimit:
    """Values at the 32,767-character cell limit must not lose characters.

    Prefixing such a value would push it over the limit and openpyxl
    would silently drop the final character, so the cell keeps the
    original value marked as text instead.
    """

    def test_leading_whitespace_value_at_limit_is_kept_intact(self):
        value = " =" + "a" * 32764 + "Z"
        assert len(value) == 32767
        content = PorterXLSXFormatter().encode([{"name": value}])
        cell = _load_cells(content).cell(row=2, column=1)
        assert cell.value == value
        assert cell.data_type != "f"
        assert cell.quotePrefix

    def test_formula_value_at_limit_is_kept_intact(self):
        value = "=" + "a" * 32765 + "Z"
        assert len(value) == 32767
        content = PorterXLSXFormatter().encode([{"name": value}])
        cell = _load_cells(content).cell(row=2, column=1)
        assert cell.value == value
        assert cell.data_type != "f"
        assert cell.quotePrefix

    def test_schema_value_at_limit_is_kept_intact(self):
        value = " =" + "a" * 32764 + "Z"
        _, content = SchemaXLSXFormatter().format("export", [{"name": value, "estimate": 5}], _FakeSchema)
        cell = _load_cells(content).cell(row=2, column=1)
        assert cell.value == value
        assert cell.data_type != "f"
        assert cell.quotePrefix

    def test_value_over_limit_is_truncated_to_limit_not_below(self):
        value = " =" + "a" * 40000 + "Z"
        content = PorterXLSXFormatter().encode([{"name": value}])
        cell = _load_cells(content).cell(row=2, column=1)
        assert cell.value == value[:32767]
        assert cell.data_type != "f"

    def test_plain_long_value_starting_with_apostrophe_is_unchanged(self):
        value = "'" + "a" * 32767
        content = PorterXLSXFormatter().encode([{"name": value}])
        cell = _load_cells(content).cell(row=2, column=1)
        assert cell.value == value[:32767]

    def test_many_at_limit_rows_are_each_kept_intact(self):
        # Every row needs the repair, so each one has to land on its own
        # row rather than piling onto whichever row a scan would find.
        values = [" =" + "a" * 32764 + str(i) for i in range(5)]
        assert all(len(value) == 32767 for value in values)
        content = PorterXLSXFormatter().encode([{"name": value} for value in values])
        ws = _load_cells(content)
        for offset, value in enumerate(values):
            cell = ws.cell(row=offset + 2, column=1)
            assert cell.value == value
            assert cell.data_type != "f"
            assert cell.quotePrefix

    def test_repairing_many_rows_does_not_read_max_row(self):
        # max_row scans every stored cell, so reading it once per
        # repaired row makes an export full of at-limit values
        # quadratic. The caller passes the row index instead.
        worksheet = Workbook().active

        class WorksheetWithoutMaxRow:
            def append(self, row):
                worksheet.append(row)

            def cell(self, row, column):
                return worksheet.cell(row=row, column=column)

            @property
            def max_row(self):
                raise AssertionError("max_row must not be read while appending rows")

        guarded = WorksheetWithoutMaxRow()
        values = [" =" + "a" * 32764 + str(i) for i in range(5)]
        for row_index, value in enumerate(values, start=1):
            append_sanitized_xlsx_row(guarded, [value], row_index)
        for row_index, value in enumerate(values, start=1):
            cell = worksheet.cell(row=row_index, column=1)
            assert cell.value == value
            assert cell.quotePrefix

    def test_original_apostrophe_before_trigger_is_kept(self):
        # Sanitization adds nothing here, so the apostrophe is the user's
        # own character and must not be stripped as if it were a prefix.
        value = "'=" + "a" * 32765 + "Z"
        assert len(value) == 32768
        content = PorterXLSXFormatter().encode([{"name": value}])
        cell = _load_cells(content).cell(row=2, column=1)
        assert cell.value == value[:32767]
