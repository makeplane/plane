/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { differenceInCalendarDays } from "date-fns";
import { describe, expect, it } from "vitest";
import { getCalendarAdapter, resolveCalendarSystem } from "../src/adapters";
import { hijriCalendar, isHijriCalendarSupported } from "../src/adapters/hijri";

/** Builds a local-midnight Gregorian Date, avoiding the UTC shift of `new Date("2024-08-22")`. */
const g = (year: number, monthIndex: number, day: number) => new Date(year, monthIndex, day);

describe("hijriCalendar", () => {
  it("is supported on this runtime", () => {
    expect(isHijriCalendarSupported()).toBe(true);
    expect(hijriCalendar.isSupported()).toBe(true);
  });

  it("reports Hijri parts for known Gregorian dates", () => {
    // Tabular (civil) rule: 22 August 2024 is 16 Safar 1446, and 1 Muharram 1446 is 8 July 2024.
    expect(hijriCalendar.toParts(g(2024, 7, 22))).toEqual({ year: 1446, month: 2, day: 16 });
    expect(hijriCalendar.toParts(g(2024, 6, 8))).toEqual({ year: 1446, month: 1, day: 1 });
    // Saturday 19 December 2026 is 9 Rajab 1448, as the Iranian calendars print it.
    expect(hijriCalendar.toParts(g(2026, 11, 19))).toEqual({ year: 1448, month: 7, day: 9 });
  });

  it("converts Hijri parts back to the right Gregorian day, at local midnight", () => {
    const date = hijriCalendar.fromParts(1446, 2, 16);
    expect(date).toEqual(g(2024, 7, 22));
    expect([date.getHours(), date.getMinutes(), date.getSeconds()]).toEqual([0, 0, 0]);
    expect(hijriCalendar.fromParts(1446, 1, 1)).toEqual(g(2024, 6, 8));
  });

  it("round-trips 1000 dates without drifting", () => {
    for (let i = 0; i < 1000; i++) {
      const date = new Date(2000, 0, 1 + i * 7);
      const parts = hijriCalendar.toParts(date);
      expect(hijriCalendar.fromParts(parts.year, parts.month, parts.day)).toEqual(date);
    }
  });

  it("alternates 30 and 29 day months, with a 30 day last month in a leap year", () => {
    for (let month = 1; month <= 11; month++) {
      expect(hijriCalendar.getMonthLength(1446, month)).toBe(month % 2 === 1 ? 30 : 29);
    }
    expect(hijriCalendar.getMonthLength(1446, 12)).toBe(29);
    expect(hijriCalendar.getMonthLength(1445, 12)).toBe(30);
  });

  it("makes a year 354 or 355 days", () => {
    for (const year of [1440, 1445, 1446, 1447]) {
      const days = differenceInCalendarDays(
        hijriCalendar.fromParts(year + 1, 1, 1),
        hijriCalendar.fromParts(year, 1, 1)
      );
      expect([354, 355]).toContain(days);
    }
  });

  it("lays a month out as 42 cells starting on the requested weekday", () => {
    for (const weekStartsOn of [0, 1, 6]) {
      const grid = hijriCalendar.getMonthGrid(1446, 2, weekStartsOn);
      expect(grid).toHaveLength(42);
      expect(grid[0]?.getDay()).toBe(weekStartsOn);
      expect(grid.some((day) => hijriCalendar.toParts(day).day === 1 && hijriCalendar.toParts(day).month === 2)).toBe(
        true
      );
    }
  });

  it("wraps month stepping across the year", () => {
    expect(hijriCalendar.addMonths({ year: 1446, month: 12 }, 1)).toEqual({ year: 1447, month: 1 });
    expect(hijriCalendar.addMonths({ year: 1446, month: 1 }, -1)).toEqual({ year: 1445, month: 12 });
  });

  it("names the 12 months and 7 weekdays in Arabic, Saturday first when asked", () => {
    const months = hijriCalendar.getMonthNames("long");
    expect(months).toHaveLength(12);
    expect(months[0]).toBe("محرم");
    expect(months[6]).toBe("رجب");
    expect(months[8]).toBe("رمضان");
    expect(months[2]).toBe("ربيع الأول");
    expect(hijriCalendar.getWeekdayNames("long", 6)[0]).toBe("السبت");
    expect(hijriCalendar.getWeekdayNames("long", 6)[6]).toBe("الجمعة");
  });

  it("formats with the Hijri year and Arabic-Indic digits", () => {
    const text = hijriCalendar.format(g(2024, 7, 22), { year: "numeric", month: "long", day: "numeric" });
    expect(text).toContain("١٦ صفر ١٤٤٦");
    expect(hijriCalendar.format(g(2026, 11, 19), { day: "numeric" })).toBe("٩");
  });

  it("degrades an invalid date to NaN parts instead of throwing", () => {
    expect(hijriCalendar.toParts(new Date(Number.NaN)).year).toBeNaN();
  });
});

describe("calendar registry with Hijri", () => {
  it("resolves and returns the Hijri adapter", () => {
    expect(resolveCalendarSystem("hijri")).toBe("hijri");
    expect(getCalendarAdapter("hijri").system).toBe("hijri");
  });

  it("still falls back to Gregorian for anything unknown", () => {
    expect(resolveCalendarSystem("lunar")).toBe("gregorian");
  });
});
