/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { CalendarSystem } from "./types";

const SATURDAY = 6;

/**
 * Whether a calendar is laid out right to left. The Persian and Hijri calendars are: the week runs
 * from the right-hand column to the left, so Saturday is on the right and Friday on the left.
 */
export const isRtlCalendar = (system: CalendarSystem): boolean => system !== "gregorian";

/**
 * The day a week starts on in a calendar: whatever the user chose for Gregorian, always Saturday for
 * Persian and Hijri, whose week begins there. `weekStartsOn` is 0 = Sunday … 6 = Saturday.
 */
export const calendarWeekStart = (system: CalendarSystem, weekStartsOn = 0): number =>
  isRtlCalendar(system) ? SATURDAY : weekStartsOn;
