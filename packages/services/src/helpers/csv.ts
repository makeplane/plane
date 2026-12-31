/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type TCSVColumn<TRow> = {
  label: string;
  value: (row: TRow) => string | number | null | undefined;
};

// Same rule as sanitize_csv_value in apps/api/plane/utils/csv_utils.py, so both exports write text the same way.
const sanitizeCSVValue = <V>(value: V) =>
  typeof value === "string" && /^[=+\-@\t\r\n]/.test(value) ? `'${value}` : value;

/**
 * @description Builds the headers and rows of a CSV file. Columns are keyed by position, because two headers can read
 * the same and the file must keep both.
 * @param {TCSVColumn<TRow>[]} columns
 * @param {TRow[]} rows
 */
export const getCSVTable = <TRow>(columns: TCSVColumn<TRow>[], rows: TRow[]) => ({
  columnHeaders: columns.map(({ label }, index) => ({ key: `${index}`, displayLabel: sanitizeCSVValue(label) })),
  rows: rows.map((row) =>
    Object.fromEntries(columns.map(({ value }, index) => [`${index}`, sanitizeCSVValue(value(row)) ?? "-"]))
  ),
});
