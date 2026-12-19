/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { addDays, differenceInCalendarDays, startOfDay } from "date-fns";
import type {
  CalendarAdapter,
  CalendarDateParts,
  CalendarFormatOptions,
  CalendarMonthParts,
  CalendarSystem,
} from "../types";

/**
 * Builds the adapter of a non-Gregorian calendar that `Intl` can read but not write.
 *
 * `Intl` converts Gregorian → calendar but not the reverse, so `fromParts` inverts it by seeding a
 * Gregorian guess and bisecting over whole days on `toParts`. The Persian and Hijri adapters differ
 * only in this configuration; everything else — grid, stepping, names, formatting — is shared.
 */
export type IntlCalendarConfig = {
  system: CalendarSystem;
  /** The `calendar` option handed to `Intl.DateTimeFormat`. */
  intlCalendar: string;
  /** BCP 47 locale the adapter formats in. */
  locale: string;
  /** First and last calendar year whose conversion is trusted; outside it the adapter refuses. */
  minYear: number;
  maxYear: number;
  /** A Gregorian guess for the first day of a calendar month, close enough to bracket the answer. */
  seed: (year: number, month: number) => Date;
  /** Starting bracket, in days, around the seed for the inverse search. */
  initialBracketDays: number;
  /** A year whose months are named, so the names come from real conversions rather than a table. */
  namesYear: number;
  /** A Gregorian day and the month number a calendar-aware host reports for it. */
  probe: { date: Date; month: string };
};

const GRID_CELLS = 42;
const MONTHS_PER_YEAR = 12;
const MAX_SEARCH_STEPS = 24;
const MAX_BRACKET_DAYS = 4096;
const MAX_MONTH_LENGTH = 31;
const MIN_MONTH_LENGTH = 29;

/** `fa` locales emit Persian digits (۰-۹) and `ar` ones Arabic-Indic digits (٠-٩); `parseInt` yields `NaN` on both. */
const toLatinDigits = (value: string): string =>
  value.replace(/[۰-۹٠-٩]/g, (digit) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(digit) + "٠١٢٣٤٥٦٧٨٩".indexOf(digit) + 1));

const compareParts = (parts: CalendarDateParts, target: CalendarDateParts): number =>
  parts.year - target.year || parts.month - target.month || parts.day - target.day;

export const createIntlCalendar = (config: IntlCalendarConfig) => {
  const { system, intlCalendar, locale, minYear, maxYear, seed, initialBracketDays, namesYear, probe } = config;

  const dayFormatter = new Intl.DateTimeFormat(locale, {
    calendar: intlCalendar,
    year: "numeric",
    month: "numeric",
    day: "numeric",
  });

  const readNumber = (date: Date, type: Intl.DateTimeFormatPartTypes): number => {
    const raw = dayFormatter.formatToParts(date).find((part) => part.type === type)?.value ?? "0";
    return Number.parseInt(toLatinDigits(raw), 10);
  };

  /** Whether this runtime can really convert; a host without the calendar silently reports Gregorian. */
  const isSupported = (): boolean => {
    try {
      const month = dayFormatter.formatToParts(probe.date).find((part) => part.type === "month")?.value;
      return month === probe.month || (month !== undefined && toLatinDigits(month) === probe.month);
    } catch {
      return false;
    }
  };

  /** An `Invalid Date` yields `NaN` parts, as the Gregorian adapter does, because `toParts` is in a render path. */
  const readParts = (date: Date): CalendarDateParts => {
    if (Number.isNaN(date.getTime())) return { year: Number.NaN, month: Number.NaN, day: Number.NaN };
    return { year: readNumber(date, "year"), month: readNumber(date, "month"), day: readNumber(date, "day") };
  };

  const fromPartsCache = new Map<string, Date>();

  const invertToGregorian = (year: number, month: number, day: number): Date => {
    const cacheKey = `${year}:${month}:${day}`;
    const cached = fromPartsCache.get(cacheKey);
    if (cached) return new Date(cached.getTime());

    // `Number.isInteger`, not a range test: `NaN` passes both `< min` and `> max` as false.
    if (
      !Number.isInteger(year) ||
      !Number.isInteger(month) ||
      !Number.isInteger(day) ||
      year < minYear ||
      year > maxYear
    ) {
      return new Date(year, 0, 1);
    }

    const target: CalendarDateParts = { year, month, day };
    const origin = startOfDay(seed(year, month));

    // Establish "low is before the target, high is not" as day offsets from the seed.
    let span = initialBracketDays;
    while (compareParts(readParts(addDays(origin, -span)), target) >= 0 && span < MAX_BRACKET_DAYS) span *= 2;
    while (compareParts(readParts(addDays(origin, span)), target) < 0 && span < MAX_BRACKET_DAYS) span *= 2;

    let low = -span;
    let high = span;
    for (let step = 0; step < MAX_SEARCH_STEPS && high - low > 1; step++) {
      const midpoint = Math.floor((low + high) / 2);
      if (compareParts(readParts(addDays(origin, midpoint)), target) < 0) low = midpoint;
      else high = midpoint;
    }

    const result = startOfDay(addDays(origin, high));
    fromPartsCache.set(cacheKey, result);
    return new Date(result.getTime());
  };

  const dayCount = (year: number, month: number): number => {
    // An out-of-range year makes both probes return the same placeholder, a length of 0.
    if (!Number.isInteger(year) || year < minYear || year > maxYear) return MIN_MONTH_LENGTH;
    const firstOfMonth = invertToGregorian(year, month, 1);
    if (month !== MONTHS_PER_YEAR) {
      return Math.round(differenceInCalendarDays(invertToGregorian(year, month + 1, 1), firstOfMonth));
    }
    // The last month cannot be differenced against the next year's first day at the edge of the
    // supported range, so walk forward and let `Intl` report the rollover.
    for (let length = MAX_MONTH_LENGTH; length >= 28; length--) {
      const parts = readParts(addDays(firstOfMonth, length - 1));
      if (parts.year === year && parts.month === month) return length;
    }
    return MIN_MONTH_LENGTH;
  };

  const adapter: CalendarAdapter = {
    system,
    locale,

    toParts: (date: Date): CalendarDateParts => readParts(date),

    fromParts: (year: number, month: number, day: number): Date => invertToGregorian(year, month, day),

    getMonthLength: (year: number, month: number): number => dayCount(year, month),

    getMonthGrid: (year: number, month: number, weekStartsOn = 0): Date[] => {
      const first = invertToGregorian(year, month, 1);
      const leading = (first.getDay() - weekStartsOn + 7) % 7;
      const gridStart = addDays(first, -leading);
      return Array.from({ length: GRID_CELLS }, (_, index) => startOfDay(addDays(gridStart, index)));
    },

    addMonths: ({ year, month }: CalendarMonthParts, delta: number): CalendarMonthParts => {
      const zeroBased = year * MONTHS_PER_YEAR + (month - 1) + delta;
      return {
        year: Math.floor(zeroBased / MONTHS_PER_YEAR),
        month: (((zeroBased % MONTHS_PER_YEAR) + MONTHS_PER_YEAR) % MONTHS_PER_YEAR) + 1,
      };
    },

    getMonthStart: ({ year, month }: CalendarMonthParts): Date => startOfDay(invertToGregorian(year, month, 1)),

    // The option bag maps straight onto `Intl`'s own vocabulary, so no token translation is needed.
    format: (date: Date, options: CalendarFormatOptions = {}): string => {
      // An empty bag makes `Intl` emit the bare date, which is not what any call site wants.
      if (!options.year && !options.month && !options.day && !options.weekday) {
        return new Intl.DateTimeFormat(locale, {
          calendar: intlCalendar,
          year: "numeric",
          month: "short",
          day: "numeric",
        }).format(date);
      }
      const { dayOrdinal: _dayOrdinal, ...intlOptions } = options;
      return new Intl.DateTimeFormat(locale, { calendar: intlCalendar, ...intlOptions }).format(date);
    },

    getMonthNames: (style: "long" | "short" | "narrow"): string[] => {
      const formatter = new Intl.DateTimeFormat(locale, { calendar: intlCalendar, month: style });
      return Array.from({ length: MONTHS_PER_YEAR }, (_, index) =>
        formatter.format(invertToGregorian(namesYear, index + 1, 1))
      );
    },

    getWeekdayNames: (style: "long" | "short" | "narrow", weekStartsOn = 0): string[] => {
      const formatter = new Intl.DateTimeFormat(locale, { weekday: style });
      // 1 Aug 2021 was a Sunday, so stepping forward covers every weekday in order.
      const knownSunday = new Date(2021, 7, 1);
      const names = Array.from({ length: 7 }, (_, index) => formatter.format(addDays(knownSunday, index)));
      return [...names.slice(weekStartsOn), ...names.slice(0, weekStartsOn)];
    },

    isSupported,
  };

  return { adapter, isSupported, dayCount };
};
