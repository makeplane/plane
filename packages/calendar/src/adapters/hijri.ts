/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { addDays } from "date-fns";
import { createIntlCalendar } from "./intl-calendar";

/**
 * Hijri (lunar) calendar in its tabular, "civil" form: 12 months alternating 30 and 29 days, with a
 * leap day in the last month eleven years in thirty. Names, weekdays and digits are Arabic
 * (`ar-SA`, Arabic-Indic digits).
 *
 * The tabular form is chosen over Umm al-Qura because it matches the Iranian calendars (19 December
 * 2026 is 9 Rajab 1448 there, 10 Rajab in Umm al-Qura) and because it is a pure rule: the browser and
 * the server (`apps/api/plane/utils/calendar_format.py`) give the same date for the same day. The
 * cost is that a day may differ by one from a moon-sighting announcement. Changing `INTL_CALENDAR`
 * (and the Python formatter) is all a different convention would take.
 */
const INTL_CALENDAR = "islamic-civil";

/** 1 Muharram 1 AH, proleptic Gregorian, close enough to seed the search. */
const EPOCH = new Date(622, 6, 19);
const DAYS_PER_YEAR = 354.367;
const DAYS_PER_MONTH = 29.53;

const hijri = createIntlCalendar({
  system: "hijri",
  intlCalendar: INTL_CALENDAR,
  locale: `ar-SA-u-ca-${INTL_CALENDAR}-nu-arab`,
  minYear: 1000,
  maxYear: 1800,
  seed: (year, month) => addDays(EPOCH, Math.round((year - 1) * DAYS_PER_YEAR + (month - 1) * DAYS_PER_MONTH)),
  initialBracketDays: 64,
  namesYear: 1446,
  // 22 August 2024 falls in the second month, Safar.
  probe: { date: new Date(2024, 7, 22), month: "2" },
});

export const isHijriCalendarSupported = hijri.isSupported;

export const hijriDayCount = hijri.dayCount;

export const hijriCalendar = hijri.adapter;
