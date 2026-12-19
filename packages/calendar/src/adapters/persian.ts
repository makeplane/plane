/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { createIntlCalendar } from "./intl-calendar";

/**
 * Persian year Y begins in Gregorian year Y + 621 (Nowruz, 20 or 21 March), but Persian month M
 * starts roughly 2.5 months *after* Gregorian month M, so every valid date lands 78–114 days after
 * this seed. That is why the starting bracket below is narrower than the answer and the search's
 * widening loop always fires once: it is load-bearing, not a safety net.
 */
const SEED_YEAR_OFFSET = 621;

/**
 * CLDR's conversion is exact for Persian years 1178–1633. `Intl` extrapolates outside it rather
 * than failing, which silently produces wrong dates, so the adapter refuses instead.
 */
const persian = createIntlCalendar({
  system: "persian",
  intlCalendar: "persian",
  locale: "fa-IR-u-ca-persian",
  minYear: 1178,
  maxYear: 1633,
  seed: (year, month) => new Date(year + SEED_YEAR_OFFSET, month - 1, 1),
  initialBracketDays: 64,
  namesYear: 1403,
  // Persian 1403-06-01 is 22 August 2024.
  probe: { date: new Date(2024, 7, 22), month: "6" },
});

export const isPersianCalendarSupported = persian.isSupported;

/** Exposed for tests and for the picker's month-length shortcut. */
export const persianDayCount = persian.dayCount;

export const persianCalendar = persian.adapter;
