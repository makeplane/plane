# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Utility functions for safe spreadsheet exports (CSV and XLSX)
# Characters that trigger formula evaluation in spreadsheet applications.
# The full-width variants are read as formulas in some locales.
_CSV_FORMULA_TRIGGERS = frozenset(("=", "+", "-", "@", "\t", "\r", "\n", "＝", "＋", "－", "＠"))

# Spreadsheet applications trim leading whitespace before deciding whether a
# cell is a formula, so the check has to look past it as well.
_CSV_LEADING_WHITESPACE = " \t\r\n\v\f"


def sanitize_csv_value(value):
    """Sanitize a value for CSV/XLSX export to prevent formula injection.

    Prefixes string values whose first non-whitespace character triggers
    formula evaluation with a single quote so spreadsheet applications treat
    them as text instead of evaluating them as formulas. A value such as
    " =1+2" is covered too: the spreadsheet trims the leading space and
    would otherwise evaluate the rest.

    See: https://owasp.org/www-community/attacks/CSV_Injection
    """
    if isinstance(value, str) and value:
        stripped = value.lstrip(_CSV_LEADING_WHITESPACE)
        # Tab, CR and LF are triggers in their own right, so the original
        # first character has to be checked before lstrip removes them.
        if value[0] in ("\t", "\r", "\n") or (stripped and stripped[0] in _CSV_FORMULA_TRIGGERS):
            return "'" + value
    return value


def sanitize_csv_row(row):
    """Sanitize all values in a CSV/XLSX row."""
    return [sanitize_csv_value(v) for v in row]


# Excel caps a cell at 32,767 characters and openpyxl silently drops
# anything past that when writing.
_XLSX_CELL_CHAR_LIMIT = 32767


def append_sanitized_xlsx_row(worksheet, row, row_index):
    """Append a sanitized row to an XLSX worksheet.

    row_index is the 1-based index the appended row will occupy. The
    caller tracks it because reading it back from the worksheet means
    worksheet.max_row, which scans every stored cell; doing that for
    each row needing repair would make a large export quadratic when
    many rows need it.

    Prefixing a value that is already at the cell character limit would
    push it over and lose its final character to truncation. Those cells
    keep the original value instead, marked as text with quotePrefix --
    the spreadsheet's own text marker, playing the role the apostrophe
    plays in CSV -- and stored with a string cell type so the value is
    not read back as a formula. No character is added or dropped; a
    value longer than the limit itself is still truncated to the limit,
    as any XLSX cell is.
    """
    sanitized_row = sanitize_csv_row(row)
    worksheet.append(sanitized_row)
    # Work out from the values, not the cells: openpyxl already truncates
    # over-limit strings when they are assigned to a cell. Comparing each
    # original with its sanitized form tells whether a prefix was actually
    # added, so a long value that already starts with an apostrophe keeps
    # it. Rows with nothing to repair return here.
    repairs = [
        (index, original)
        for index, (original, sanitized) in enumerate(zip(row, sanitized_row))
        if isinstance(original, str)
        and sanitized == "'" + original
        and len(sanitized) > _XLSX_CELL_CHAR_LIMIT
    ]
    if not repairs:
        return
    for index, original in repairs:
        cell = worksheet.cell(row=row_index, column=index + 1)
        cell.value = original[:_XLSX_CELL_CHAR_LIMIT]
        cell.data_type = "s"
        cell.quotePrefix = True
