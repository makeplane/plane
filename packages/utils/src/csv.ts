/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * @description Builds CSV text: every cell is quoted, and a cell that a spreadsheet would read as a formula gets a
 * leading quote, as sanitize_csv_value in apps/api/plane/utils/csv_utils.py does.
 * @param {string[][]} rows
 */
export const getCSVContent = (rows: string[][]) =>
  rows
    .map((row) =>
      row.map((cell) => `"${(/^[=+\-@\t\r\n]/.test(cell) ? `'${cell}` : cell).replaceAll('"', '""')}"`).join(",")
    )
    .join("\n");
