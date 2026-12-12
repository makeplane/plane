# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Utility functions for safe spreadsheet exports (CSV and XLSX)
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

# Characters that trigger formula evaluation in spreadsheet applications
_CSV_FORMULA_TRIGGERS = frozenset(("=", "+", "-", "@", "\t", "\r", "\n"))


def sanitize_csv_value(value):
    """Sanitize a value for CSV/XLSX export to prevent formula injection.

    Prefixes string values starting with formula-triggering characters
    with a single quote so spreadsheet applications treat them as text
    instead of evaluating them as formulas.

    See: https://owasp.org/www-community/attacks/CSV_Injection
    """
    if isinstance(value, str) and value and value[0] in _CSV_FORMULA_TRIGGERS:
        return "'" + value
    return value


def sanitize_csv_row(row):
    """Sanitize all values in a CSV/XLSX row."""
    return [sanitize_csv_value(v) for v in row]


def sanitize_xlsx_row(row):
    """Sanitize all values in an XLSX row.

    Removes the control characters openpyxl refuses to write (it raises
    IllegalCharacterError, e.g. for the vertical tab Word uses as a line break),
    then applies the same formula-injection guard as CSV. Removing first keeps a
    formula behind a control character from slipping past the guard.
    """
    return [sanitize_csv_value(ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v) for v in row]
