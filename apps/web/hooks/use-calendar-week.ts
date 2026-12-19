/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import {
  calendarWeekStart,
  getCalendarAdapter,
  isRtlCalendar,
  resolveCalendarSystem,
} from "@plane/blocks/property-select";
import type { EStartOfTheWeek } from "@plane/types";
import { useUserProfile } from "@/hooks/store/user";

/**
 * How the user's calendar lays a week out: the day it starts on and whether it runs right to left.
 *
 * The Persian and Hijri calendars always start the week on Saturday and put it on the right, so the
 * profile's `start_of_the_week` only applies to the Gregorian calendar. The system comes from the
 * adapter that is actually in use, because a runtime without the calendar falls back to Gregorian.
 */
export const useCalendarWeek = () => {
  const { data } = useUserProfile();
  const system = getCalendarAdapter(resolveCalendarSystem(data?.calendar_system)).system;
  return {
    system,
    isRtl: isRtlCalendar(system),
    startOfWeek: calendarWeekStart(system, data?.start_of_the_week) as EStartOfTheWeek,
  };
};

/**
 * Puts the days of a week in the order they are drawn left to right. A right-to-left calendar draws
 * its first day, Saturday, in the right-hand column, so its days run backwards on screen.
 */
export const inDrawingOrder = <T>(days: T[], isRtl: boolean): T[] =>
  isRtl ? days.map((_, index) => days[days.length - 1 - index] as T) : days;
