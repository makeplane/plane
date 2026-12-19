/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { CalendarAdapter, CalendarSystem } from "../types";
import { gregorianCalendar } from "./gregorian";
import { hijriCalendar, isHijriCalendarSupported } from "./hijri";
import { isPersianCalendarSupported, persianCalendar } from "./persian";

export { gregorianCalendar, toCalendarFormatOptions } from "./gregorian";
export { hijriCalendar, hijriDayCount, isHijriCalendarSupported } from "./hijri";
export { isPersianCalendarSupported, persianCalendar, persianDayCount } from "./persian";

/**
 * Narrows an untrusted value — an API payload, a migration-era row, a localStorage entry — to a
 * known system. Anything unrecognised becomes Gregorian, which is what every existing user already
 * sees, so an unknown value degrades to current behaviour rather than to a wrong calendar.
 */
export const resolveCalendarSystem = (value: unknown): CalendarSystem => {
  if (value === "persian") return "persian";
  if (value === "hijri") return "hijri";
  return "gregorian";
};

/**
 * The adapter for a system. A request on a runtime without that calendar (`persian`, `islamic-civil`)
 * returns the Gregorian adapter instead of one that would report its month names over Gregorian
 * dates.
 */
export const getCalendarAdapter = (system: CalendarSystem = "gregorian"): CalendarAdapter => {
  const resolved = resolveCalendarSystem(system);
  if (resolved === "persian" && isPersianCalendarSupported()) return persianCalendar;
  if (resolved === "hijri" && isHijriCalendarSupported()) return hijriCalendar;
  return gregorianCalendar;
};
