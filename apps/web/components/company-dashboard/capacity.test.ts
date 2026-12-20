/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { costTrendRows, formatMoney, loadBand } from "./capacity";

describe("loadBand", () => {
  it("reads a share of capacity in four bands, and nothing for no capacity", () => {
    expect(loadBand(null)).toBeNull();
    expect(loadBand(0)).toBe("low");
    expect(loadBand(49)).toBe("low");
    expect(loadBand(50)).toBe("ok");
    expect(loadBand(100)).toBe("ok");
    expect(loadBand(101)).toBe("high");
    expect(loadBand(120)).toBe("high");
    expect(loadBand(121)).toBe("over");
  });
});

describe("formatMoney", () => {
  it("shows a dash for an amount that is not known, and the amount with its currency otherwise", () => {
    expect(formatMoney(null, "USD")).toBe("—");
    expect(formatMoney(40, "USD")).toContain("40");
    expect(formatMoney(40, "USD")).toContain("$");
  });
});

describe("costTrendRows", () => {
  it("puts each week on one row with an amount per currency, keeping the order of the weeks", () => {
    const rows = costTrendRows([
      { start: "2026-12-01", end: "2026-12-07", currency: "USD", actual: 10 },
      { start: "2026-12-01", end: "2026-12-07", currency: "IRR", actual: null },
      { start: "2026-12-08", end: "2026-12-14", currency: "USD", actual: 4 },
      { start: "2026-12-08", end: "2026-12-14", currency: "IRR", actual: 7 },
    ]);

    expect(rows).toEqual([
      { start: "2026-12-01", end: "2026-12-07", amounts: { USD: 10, IRR: null } },
      { start: "2026-12-08", end: "2026-12-14", amounts: { USD: 4, IRR: 7 } },
    ]);
  });
});
