/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { averageProgress, openSeries, overdueMix, weekOverWeek, atRiskCount } from "./summary";

const week = (created: number, delivered: number) => ({
  start: "2026-12-01",
  end: "2026-12-07",
  created,
  delivered,
});

describe("openSeries", () => {
  it("walks the open work back from today through the weeks, so it ends on the open count", () => {
    // week 1 nets +6 (10 created, 4 delivered), week 2 nets -4 (2 created, 6 delivered): 14 open after week 1, 10 after week 2
    const trend = [week(10, 4), week(2, 6)];
    expect(openSeries(10, trend)).toEqual([14, 10]);
  });

  it("is empty without weeks", () => {
    expect(openSeries(5, [])).toEqual([]);
  });
});

describe("weekOverWeek", () => {
  it("compares the last week's deliveries with the week before", () => {
    expect(weekOverWeek([week(0, 3), week(0, 8)])).toEqual({ direction: "up", count: 5 });
    expect(weekOverWeek([week(0, 8), week(0, 3)])).toEqual({ direction: "down", count: 5 });
    expect(weekOverWeek([week(0, 3), week(0, 3)])).toEqual({ direction: "flat", count: 0 });
  });

  it("says nothing with fewer than two weeks", () => {
    expect(weekOverWeek([week(0, 3)])).toBeNull();
    expect(weekOverWeek([])).toBeNull();
  });
});

describe("atRiskCount and averageProgress", () => {
  const projects = [
    { overdue: 0, progress: 40 },
    { overdue: 2, progress: 60 },
  ] as const;

  it("counts the projects that have overdue work", () => {
    expect(atRiskCount(projects)).toBe(1);
  });

  it("averages progress across the projects, and says nothing without any", () => {
    expect(averageProgress(projects)).toBe(50);
    expect(averageProgress([])).toBeNull();
  });
});

describe("overdueMix", () => {
  it("splits the overdue work by age and gives shares that add up to the whole", () => {
    expect(overdueMix({ week: 2, month: 1, older: 1 })).toEqual({
      total: 4,
      parts: [
        { key: "week", count: 2, percent: 50 },
        { key: "month", count: 1, percent: 25 },
        { key: "older", count: 1, percent: 25 },
      ],
    });
  });

  it("has no parts when nothing is overdue", () => {
    expect(overdueMix({ week: 0, month: 0, older: 0 })).toEqual({ total: 0, parts: [] });
  });
});
