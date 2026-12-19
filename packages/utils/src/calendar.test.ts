/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { addDays } from "date-fns";
import { describe, expect, it } from "vitest";
import { EStartOfTheWeek } from "@plane/types";
import { generateCalendarData, getCalendarPayloadBucket } from "./calendar";
import { renderFormattedPayloadDate } from "./datetime";

const gridFor = (
  date: Date,
  system: "gregorian" | "persian" | "hijri",
  startOfWeek: EStartOfTheWeek = EStartOfTheWeek.SATURDAY
) => {
  const payload = generateCalendarData(null, date, startOfWeek, system);
  const { year, month } = getCalendarPayloadBucket(date, system);
  return Object.values(payload[`y-${year}`]?.[`m-${month}`] ?? {}).flatMap((week) => Object.keys(week));
};

describe("getCalendarPayloadBucket", () => {
  it("points at the month a Persian month starts in", () => {
    // 4 December 2026 is in Azar 1405, which starts on 22 November
    const date = new Date(2026, 11, 4);

    expect(getCalendarPayloadBucket(date, "persian")).toEqual({ year: 2026, month: 10 });
    expect(gridFor(date, "persian")).toContain("2026-12-04");
  });

  it("crosses the Gregorian year boundary", () => {
    // 5 January 2027 is in Dey 1405, which starts on 22 December 2026
    expect(getCalendarPayloadBucket(new Date(2027, 0, 5), "persian")).toEqual({ year: 2026, month: 11 });
  });

  it("is the date's own month in the Gregorian calendar", () => {
    expect(getCalendarPayloadBucket(new Date(2026, 11, 4), "gregorian")).toEqual({ year: 2026, month: 11 });
  });

  it.each(["gregorian", "persian"] as const)("finds every day of two years in its %s grid", (system) => {
    for (let offset = 0; offset < 731; offset++) {
      const date = addDays(new Date(2026, 0, 1), offset);
      expect(gridFor(date, system)).toContain(renderFormattedPayloadDate(date));
    }
  });
});

describe("generateCalendarData week start", () => {
  const firstColumnDays = (date: Date, system: "gregorian" | "persian" | "hijri", startOfWeek: EStartOfTheWeek) =>
    gridFor(date, system, startOfWeek)
      .filter((_, index) => index % 7 === 0)
      .map((key) => new Date(`${key}T12:00:00`).getDay());

  it("starts a Persian or Hijri week on Saturday whatever the profile says", () => {
    const date = new Date(2026, 11, 4);
    for (const system of ["persian", "hijri"] as const) {
      expect(new Set(firstColumnDays(date, system, EStartOfTheWeek.SUNDAY))).toEqual(new Set([6]));
      expect(new Set(firstColumnDays(date, system, EStartOfTheWeek.MONDAY))).toEqual(new Set([6]));
    }
  });

  it("keeps the chosen start of week in the Gregorian calendar", () => {
    expect(new Set(firstColumnDays(new Date(2026, 11, 4), "gregorian", EStartOfTheWeek.MONDAY))).toEqual(new Set([1]));
  });

  it("lays a Hijri month over its own days", () => {
    // 22 August 2024 is 16 Safar 1446, a month that starts on 7 August.
    expect(gridFor(new Date(2024, 7, 22), "hijri")).toContain("2024-08-22");
    expect(gridFor(new Date(2024, 7, 22), "hijri")).toContain("2024-08-07");
  });
});
