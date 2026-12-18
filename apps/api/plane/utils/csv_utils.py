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
