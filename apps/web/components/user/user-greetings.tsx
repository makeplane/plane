/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane types
import { useTranslation } from "@plane/i18n";
import type { IUser } from "@plane/types";
// hooks
import { useCurrentTime } from "@/hooks/use-current-time";
import { useUserProfile } from "@/hooks/store/user";
// helpers
import { getClockTime, getGreetingBucket, getShortDate, getWeekdayName } from "@/helpers/calendar-display";

// each greeting is one sentence: a word for "good" next to a word for the time of day is wrong in most languages
const GREETING_KEYS = {
  morning: "home.greeting.morning",
  afternoon: "home.greeting.afternoon",
  evening: "home.greeting.evening",
} as const;

export interface IUserGreetingsView {
  user: IUser;
  /** A small greeting for the end of a row, such as the tab row of the Home page. */
  compact?: boolean;
}

export function UserGreetingsView(props: IUserGreetingsView) {
  const { user, compact = false } = props;
  // current time hook
  const { currentTime } = useCurrentTime();
  // store hooks
  const { t } = useTranslation();
  const { calendarSystem } = useUserProfile();

  // The greeting bucket is a local-time notion, so it reads the local hour directly. The clock and
  // the date line are localized, since they sit next to adapter-rendered Persian dates.
  const greeting = getGreetingBucket(currentTime.getHours());

  const weekDay = getWeekdayName(currentTime, calendarSystem);
  const date = getShortDate(currentTime, calendarSystem);
  const timeString = getClockTime(currentTime, calendarSystem, user?.user_timezone);

  return (
    <div className={compact ? "flex min-w-0 flex-col items-center text-center" : "my-6 flex flex-col items-center"}>
      <h2 className={compact ? "truncate text-h5-semibold" : "text-center text-h4-semibold"}>
        {t(GREETING_KEYS[greeting], { name: `${user?.first_name ?? ""} ${user?.last_name ?? ""}`.trim() })}
      </h2>
      <h5 className="flex items-center gap-2 font-medium text-placeholder">
        <div>{greeting === "morning" ? "🌤️" : greeting === "afternoon" ? "🌥️" : "🌙️"}</div>
        <div>
          {weekDay}, {date} {timeString}
        </div>
      </h5>
    </div>
  );
}
