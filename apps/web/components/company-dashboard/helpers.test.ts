/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { formatHours, percentOf, sortRows } from "./helpers";

describe("company dashboard helpers", () => {
  it("rounds a share half up and has none of nothing", () => {
    expect(percentOf(8, 10)).toBe(80);
    expect(percentOf(1, 8)).toBe(13);
    expect(percentOf(0, 0)).toBeNull();
  });

  it("writes seconds as hours and minutes", () => {
    expect(formatHours(167400)).toBe("46h 30m");
    expect(formatHours(0)).toBe("0h 0m");
  });

  it("sorts a copy, with missing values last either way", () => {
    const rows = [{ v: 2 }, { v: null }, { v: 5 }];

    expect(sortRows(rows, (row) => row.v, "desc").map((row) => row.v)).toEqual([5, 2, null]);
    expect(sortRows(rows, (row) => row.v, "asc").map((row) => row.v)).toEqual([2, 5, null]);
    expect(rows[0].v).toBe(2);
  });

  it("sorts text by the alphabet", () => {
    const rows = [{ v: "sara" }, { v: "ali" }];

    expect(sortRows(rows, (row) => row.v, "asc").map((row) => row.v)).toEqual(["ali", "sara"]);
  });
});
