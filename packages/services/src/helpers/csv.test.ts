/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TCSVColumn } from "./csv";
import { getCSVTable } from "./csv";

type TRow = Record<string, string | number | null | undefined>;

const column = (label: string, field: string): TCSVColumn<TRow> => ({ label, value: (row) => row[field] });

/** Reads the table the way the CSV writer does: headers in order, then each row's cells looked up by header key. */
const getLines = (columns: TCSVColumn<TRow>[], rows: TRow[]) => {
  const table = getCSVTable(columns, rows);
  return [
    table.columnHeaders.map((header) => header.displayLabel),
    ...table.rows.map((row) => table.columnHeaders.map((header) => row[header.key])),
  ];
};

describe("getCSVTable", () => {
  it.each([
    { name: "headers that become the same text", labels: ["=x", "'=x"], headers: ["'=x", "'=x"] },
    { name: "headers that are the same text", labels: ["Count", "Count"], headers: ["Count", "Count"] },
    { name: "a header that is a number", labels: ["Label", "2024"], headers: ["Label", "2024"] },
  ])("keeps both columns, in order, for $name", ({ labels, headers }) => {
    const columns = [column(labels[0], "first"), column(labels[1], "second")];
    expect(getLines(columns, [{ first: 1, second: 2 }])).toEqual([headers, [1, 2]]);
  });

  it.each(["=", "+", "-", "@", "\t", "\r", "\n"])(
    "adds a quote before %j at the start of a header or a cell",
    (char) => {
      const text = `${char}text`;
      expect(getLines([column(text, "name")], [{ name: text }])).toEqual([[`'${text}`], [`'${text}`]]);
    }
  );

  it("leaves other headers and cells as they are", () => {
    expect(getLines([column("a = b", "name")], [{ name: "Bug - 1" }, { name: "" }])).toEqual([
      ["a = b"],
      ["Bug - 1"],
      [""],
    ]);
  });

  it("keeps numbers as numbers", () => {
    expect(getLines([column("Count", "count")], [{ count: 0 }, { count: -5 }])).toEqual([["Count"], [0], [-5]]);
  });

  it("writes a plain dash for a missing value", () => {
    expect(getLines([column("Name", "name")], [{ name: null }, { name: undefined }])).toEqual([["Name"], ["-"], ["-"]]);
  });
});
