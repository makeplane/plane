/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Toggle } from "@makeplane/propel/components/toggle";
import { useTranslation } from "@plane/i18n";
import { Popover, PopoverContent, PopoverTrigger } from "@makeplane/propel/components/popover";
import { ChevronLeftOutline, ChevronRightOutline } from "@makeplane/propel/icons";
//hooks
// icons
// constants
import { getDate } from "@plane/utils";
import { MONTHS_LIST } from "@plane/constants";
import { useCalendarView } from "@/hooks/store/use-calendar-view";
import type { ICycleIssuesFilter } from "@/store/issue/cycle";
import type { IModuleIssuesFilter } from "@/store/issue/module";
import type { IProjectIssuesFilter } from "@/store/issue/project";
import type { IProjectViewIssuesFilter } from "@/store/issue/project-views";
// helpers
import { getIntlLocale, isIntlLocaleSupported } from "../utils";

interface Props {
  issuesFilterStore: IProjectIssuesFilter | IModuleIssuesFilter | ICycleIssuesFilter | IProjectViewIssuesFilter;
}
export const CalendarMonthsDropdown = observer(function CalendarMonthsDropdown(props: Props) {
  const { issuesFilterStore } = props;
  const { t, currentLocale } = useTranslation();
  const intlLocale = getIntlLocale(currentLocale);
  const isLocaleSupported = isIntlLocaleSupported(intlLocale);
  const monthYearFormatter = new Intl.DateTimeFormat(intlLocale, { month: "long", year: "numeric" });

  const formatMonthYear = (date: Date): string =>
    isLocaleSupported
      ? monthYearFormatter.format(date)
      : `${t(MONTHS_LIST[date.getMonth() + 1].i18n_title)} ${date.getFullYear()}`;

  const issueCalendarView = useCalendarView();

  const calendarLayout = issuesFilterStore.issueFilters?.displayFilters?.calendar?.layout ?? "month";

  const { activeMonthDate } = issueCalendarView.calendarFilters;

  const getWeekLayoutHeader = (): string => {
    const allDaysOfActiveWeek = issueCalendarView.allDaysOfActiveWeek;

    if (!allDaysOfActiveWeek) return "Week view";

    const daysList = Object.keys(allDaysOfActiveWeek);

    const firstDay = getDate(daysList[0]);
    const lastDay = getDate(daysList[daysList.length - 1]);

    if (!firstDay || !lastDay) return "Week view";

    // a week spans at most two months, so equal months are always in the same year
    if (firstDay.getMonth() === lastDay.getMonth()) return formatMonthYear(firstDay);

    if (!isLocaleSupported)
      return [firstDay, lastDay]
        .map((day) => `${t(MONTHS_LIST[day.getMonth() + 1].i18n_short_title)} ${day.getFullYear()}`)
        .join(" - ");

    return new Intl.DateTimeFormat(intlLocale, { month: "short", year: "numeric" }).formatRange(firstDay, lastDay);
  };

  const handleDateChange = (date: Date) => {
    issueCalendarView.updateCalendarFilters({
      activeMonthDate: date,
    });
  };

  return (
    <Popover>
      <PopoverTrigger
        disabled={calendarLayout === "week"}
        render={
          <button
            type="button"
            className="rounded-xs text-h5-semibold outline-none focus-visible:ring-2 focus-visible:ring-accent-strong"
          >
            {calendarLayout === "month" ? formatMonthYear(activeMonthDate) : getWeekLayoutHeader()}
          </button>
        }
      />
      <PopoverContent variant="rich" side="bottom" align="start" collisionPadding={12}>
        <div className="w-56 divide-y divide-subtle-1">
          <div className="flex items-center justify-between gap-2 pb-3">
            <IconButton
              variant="ghost"
              size="xs"
              aria-label={`${t("prev")} ${activeMonthDate.getFullYear() - 1}`}
              icon={<ChevronLeftOutline height={14} width={14} />}
              onClick={() => {
                const previousYear = new Date(activeMonthDate.getFullYear() - 1, activeMonthDate.getMonth(), 1);
                handleDateChange(previousYear);
              }}
            />
            <span className="text-caption-sm-regular">{activeMonthDate.getFullYear()}</span>
            <IconButton
              variant="ghost"
              size="xs"
              aria-label={`${t("next")} ${activeMonthDate.getFullYear() + 1}`}
              icon={<ChevronRightOutline height={14} width={14} />}
              onClick={() => {
                const nextYear = new Date(activeMonthDate.getFullYear() + 1, activeMonthDate.getMonth(), 1);
                handleDateChange(nextYear);
              }}
            />
          </div>
          <div className="grid grid-cols-4 items-stretch justify-items-stretch gap-4 pt-3">
            {Object.values(MONTHS_LIST).map((month, index) => (
              <Toggle
                key={month.i18n_short_title}
                size="xs"
                label={t(month.i18n_short_title)}
                aria-label={formatMonthYear(new Date(activeMonthDate.getFullYear(), index, 1))}
                pressed={activeMonthDate.getMonth() === index}
                onClick={() => {
                  const newDate = new Date(activeMonthDate.getFullYear(), index, 1);
                  handleDateChange(newDate);
                }}
              />
            ))}
          </div>
        </div>
      </PopoverContent>
    </Popover>
  );
});
