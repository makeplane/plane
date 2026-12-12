/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
// plane imports
import { useTranslation } from "@plane/i18n";
import type { TUserProfile } from "@plane/types";
import { cn, renderFormattedDate } from "@plane/utils";
// components
import { dayLabel, percentOf, sortRows } from "@/components/company-dashboard/helpers";
import { STATE_CHART_COLORS } from "@/components/project/dashboard/helpers";
// local imports
import type { TTeamDashboard } from "./service";

const DELIVERED = STATE_CHART_COLORS.completed;
// estimated stands first, so the pair is told apart by place as well as colour
const TIME_SERIES = [
  { key: "estimated", color: STATE_CHART_COLORS.unstarted },
  { key: "spent", color: STATE_CHART_COLORS.completed },
] as const;

/** Numbers on the weekly bars collide beyond this many weeks; they stay in the text of each week. */
const LABELLED_WEEKS = 6;
/** Beyond this many weeks the usual gap between bars would leave them no width on a phone. */
const SPACED_WEEKS = 14;
/** Beyond this the dates under the weekly bars carry their year. */
const LONG_RANGE_DAYS = 300;

const NUMBER = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const ROWS = "vertical-scrollbar scrollbar-sm flex max-h-56 flex-col gap-2 overflow-y-auto";

const Card = ({ title, note, children }: { title: string; note?: string; children: ReactNode }) => (
  <section className="flex min-w-0 flex-col gap-3 rounded-lg border border-subtle bg-layer-1 p-4" aria-label={title}>
    <div className="flex flex-wrap items-baseline justify-between gap-2">
      <h2 className="text-body-sm-semibold text-primary">{title}</h2>
      {note && <span className="text-body-xs-regular text-tertiary">{note}</span>}
    </div>
    {children}
  </section>
);

const Message = ({ children }: { children: ReactNode }) => (
  <div className="text-body-xs-regular text-tertiary">{children}</div>
);

/** One horizontal bar, as long as its share of the widest one. */
const Bar = ({ value, highest, color }: { value: number; highest: number; color: string }) => (
  <span aria-hidden="true" className="flex min-w-0 flex-1">
    <span className="h-2.5 rounded-e" style={{ width: `${(value / highest) * 100}%`, backgroundColor: color }} />
  </span>
);

const Name = ({ children }: { children: string }) => (
  <span className="w-28 shrink-0 truncate text-secondary" title={children}>
    {children}
  </span>
);

type TBarRow = { id: string; name: string; value: number; text: string };

/** Biggest first, equals by name. */
const mostFirst = (rows: TBarRow[]) =>
  sortRows(
    sortRows(rows, (row) => row.name, "asc"),
    (row) => row.value,
    "desc"
  );

const BarList = ({ rows, label }: { rows: TBarRow[]; label: string }) => {
  const highest = Math.max(...rows.map((row) => row.value), 1);
  return (
    <ul className={ROWS} aria-label={label}>
      {rows.map((row) => (
        <li key={row.id} className="flex items-center gap-2 text-body-xs-regular" title={`${row.name}: ${row.text}`}>
          <Name>{row.name}</Name>
          <Bar value={row.value} highest={highest} color={DELIVERED} />
          <span className="shrink-0 text-primary">{row.text}</span>
        </li>
      ))}
    </ul>
  );
};

const daysIn = (week: { start: string; end: string }) =>
  (Date.parse(week.end) - Date.parse(week.start)) / 86_400_000 + 1;

type TWeeklyProps = {
  weeks: TTeamDashboard["overall"]["weeks"];
  label: string;
  calendarSystem: TUserProfile["calendar_system"] | undefined;
};

const WeeklyDelivery = ({ weeks, label, calendarSystem }: TWeeklyProps) => {
  const { t } = useTranslation();
  const day = (date: string) => dayLabel(date, calendarSystem);
  // only the oldest week can be short; unmarked, it would read as a rise into the next one
  const short = weeks.length > 1 && daysIn(weeks[0]) < 7 ? weeks[0] : null;
  const first = weeks[0].start;
  const last = weeks[weeks.length - 1].end;
  // near a year apart the two ends can carry the same day and month
  const isLong = daysIn({ start: first, end: last }) > LONG_RANGE_DAYS;
  const edge = (date: string) => (isLong ? renderFormattedDate(date, "MMM dd, yyyy", calendarSystem) : day(date));
  const highest = Math.max(...weeks.map((week) => week.delivered), 1);
  return (
    <div className="flex flex-col gap-2">
      <ul className={cn("flex h-32 items-end", weeks.length > SPACED_WEEKS ? "gap-px" : "gap-1.5")} aria-label={label}>
        {weeks.map((week) => {
          const text = `${day(week.start)} – ${day(week.end)}: ${week.delivered}`;
          return (
            <li
              key={week.end}
              className="flex h-full min-w-0 flex-1 flex-col items-center justify-end"
              title={text}
              data-short={week === short || undefined}
            >
              <span className="sr-only">{text}</span>
              {weeks.length <= LABELLED_WEEKS && (
                <span aria-hidden="true" className="mb-1 text-body-xs-regular text-secondary">
                  {week.delivered}
                </span>
              )}
              <span
                aria-hidden="true"
                className={cn("w-full max-w-6 rounded-t", week === short && "opacity-50")}
                style={{ height: `${(week.delivered / highest) * 75}%`, backgroundColor: DELIVERED }}
              />
            </li>
          );
        })}
      </ul>
      {/* only the ends are dated: a year of dates does not fit */}
      <div className="flex justify-between gap-2 text-body-xs-regular text-tertiary">
        <span>{edge(first)}</span>
        <span>{edge(last)}</span>
      </div>
      {short && <Message>{t("team_dashboard.chart_short_week", { days: daysIn(short) })}</Message>}
    </div>
  );
};

const TimeByTeam = ({ teams, label }: { teams: TTeamDashboard["teams"]; label: string }) => {
  const { t } = useTranslation();
  const highest = Math.max(...teams.flatMap((team) => [team.figures.time.estimated, team.figures.time.spent]), 1);
  return (
    <>
      <div className="flex gap-3 text-body-xs-regular text-secondary">
        {TIME_SERIES.map((series) => (
          <span key={series.key} className="flex items-center gap-1.5">
            <span aria-hidden="true" className="size-2.5 rounded-sm" style={{ backgroundColor: series.color }} />
            {t(`team_dashboard.${series.key}`)}
          </span>
        ))}
      </div>
      <ul className={ROWS} aria-label={label}>
        {teams.map((team) => (
          <li key={team.id} className="flex items-center gap-2 text-body-xs-regular">
            <Name>{team.name}</Name>
            <span className="flex min-w-0 flex-1 flex-col gap-0.5">
              {TIME_SERIES.map((series) => (
                <span
                  key={series.key}
                  className="flex items-center gap-2"
                  title={`${t(`team_dashboard.${series.key}`)}: ${NUMBER.format(team.figures.time[series.key])}h`}
                >
                  <Bar value={team.figures.time[series.key]} highest={highest} color={series.color} />
                  <span className="w-14 shrink-0 text-primary">{NUMBER.format(team.figures.time[series.key])}h</span>
                </span>
              ))}
            </span>
          </li>
        ))}
      </ul>
    </>
  );
};

type Props = { data: TTeamDashboard; calendarSystem?: TUserProfile["calendar_system"] };

/** Four charts of the picked dates. They do not change with the view of the table below them. */
export const TeamDashboardCharts = ({ data, calendarSystem }: Props) => {
  const { t } = useTranslation();
  const { overall, teams, views } = data;
  const nothing = <Message>{t("team_dashboard.chart_nothing")}</Message>;

  const byTeam = mostFirst(
    teams.map((team) => ({
      id: team.id,
      name: team.name,
      value: team.figures.delivered,
      text: String(team.figures.delivered),
    }))
  );

  const byCategory = mostFirst(
    Object.entries(overall.categories).map(([name, count]) => ({
      id: name,
      name,
      value: count,
      text: t("team_dashboard.chart_share", { count, percent: percentOf(count, overall.delivered) ?? 0 }),
    }))
  );
  const uncategorized = overall.delivered - byCategory.reduce((sum, row) => sum + row.value, 0);

  const measured = teams.filter((team) => team.figures.time.measured > 0);

  const categories = () => {
    if (views.categories !== "ok") return <Message>{t(`team_dashboard.${views.categories}`)}</Message>;
    if (overall.delivered === 0) return nothing;
    return (
      <>
        {byCategory.length > 0 && <BarList rows={byCategory} label={t("team_dashboard.chart_categories")} />}
        {uncategorized > 0 && <Message>{t("team_dashboard.chart_uncategorized", { count: uncategorized })}</Message>}
      </>
    );
  };

  const time = () => {
    if (views.time !== "ok") return <Message>{t(`team_dashboard.${views.time}`)}</Message>;
    if (measured.length === 0) return <Message>{t("team_dashboard.chart_nothing_measured")}</Message>;
    return <TimeByTeam teams={measured} label={t("team_dashboard.chart_time")} />;
  };

  return (
    <div className="grid gap-3 lg:grid-cols-2">
      <Card
        title={t("team_dashboard.chart_weekly")}
        note={t("team_dashboard.chart_total", { count: overall.delivered })}
      >
        {overall.delivered === 0 || overall.weeks.length === 0 ? (
          nothing
        ) : (
          <WeeklyDelivery
            weeks={overall.weeks}
            label={t("team_dashboard.chart_weekly")}
            calendarSystem={calendarSystem}
          />
        )}
      </Card>
      <Card title={t("team_dashboard.chart_teams")} note={t("team_dashboard.chart_shared")}>
        {overall.delivered === 0 ? nothing : <BarList rows={byTeam} label={t("team_dashboard.chart_teams")} />}
      </Card>
      <Card title={t("team_dashboard.chart_categories")}>{categories()}</Card>
      <Card title={t("team_dashboard.chart_time")}>{time()}</Card>
    </div>
  );
};
