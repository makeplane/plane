/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ColumnDef, Row } from "@tanstack/react-table";
import { download, generateCsv, mkConfig } from "export-to-csv";
import { getCSVTable } from "@plane/services";

export const exportCSV = <T>(rows: Row<T>[], columns: ColumnDef<T>[], workspaceSlug: string) => {
  if (rows.length === 0) return;
  const exportColumns = columns.flatMap(({ meta }) =>
    meta?.export ? [{ label: meta.export.label ?? meta.export.key, value: meta.export.value }] : []
  );
  const table = getCSVTable(exportColumns, rows);
  const csvConfig = mkConfig({
    fieldSeparator: ",",
    filename: `${workspaceSlug}-analytics`,
    decimalSeparator: ".",
    columnHeaders: table.columnHeaders,
  });
  download(csvConfig)(generateCsv(csvConfig)(table.rows));
};
