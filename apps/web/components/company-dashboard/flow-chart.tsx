/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
// components
import { STATE_CHART_COLORS } from "@/components/project/dashboard/helpers";
// local imports
import { dayLabel } from "./helpers";
import type { TCompanyDashboard } from "./service";

// created always stands first in a pair, so the two are told apart by place as well as colour
const SERIES = [
  { key: "created", color: STATE_CHART_COLORS.unstarted },
  { key: "delivered", color: STATE_CHART_COLORS.completed },
] as const;

/** Numbers on the bars collide beyond this many weeks; they stay in the text of each week. */
const LABELLED_WEEKS = 6;

/** Work created against work delivered, per week. */
export const FlowChart = ({ trend }: { trend: TCompanyDashboard["trend"] }) => {
  const { t } = useTranslation();
  const highest = Math.max(...trend.flatMap((week) => [week.created, week.delivered]), 1);
  const change = trend.reduce((sum, week) => sum + week.created - week.delivered, 0);
  const sentence =
    change > 0
      ? t("company_dashboard.flow_grew", { count: change })
      : change < 0
        ? t("company_dashboard.flow_shrank", { count: -change })
        : t("company_dashboard.flow_unchanged");

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-body-xs-regular text-secondary">
        <span>{sentence}</span>
        <ul className="flex gap-3" aria-label={t("company_dashboard.legend")}>
          {SERIES.map((series) => (
            <li key={series.key} className="flex items-center gap-1.5">
              <span aria-hidden="true" className="size-2.5 rounded-sm" style={{ backgroundColor: series.color }} />
              {t(`company_dashboard.${series.key}`)}
            </li>
          ))}
        </ul>
      </div>
      <ul className="flex h-32 items-end gap-1.5" aria-label={t("company_dashboard.flow_title")}>
        {trend.map((week) => {
          const label = `${dayLabel(week.start)} – ${dayLabel(week.end)}: ${t("company_dashboard.created")} ${week.created}, ${t("company_dashboard.delivered")} ${week.delivered}`;
          return (
            <li key={week.end} className="flex h-full min-w-0 flex-1 items-end justify-center gap-0.5" title={label}>
              <span className="sr-only">{label}</span>
              {SERIES.map((series) => (
                <span
                  key={series.key}
                  aria-hidden="true"
                  className="flex h-full max-w-6 min-w-0 flex-1 flex-col items-center justify-end gap-1"
                >
                  {trend.length <= LABELLED_WEEKS && (
                    <span data-bar-value className="text-body-xs-regular text-secondary">
                      {week[series.key]}
                    </span>
                  )}
                  <span
                    className="w-full rounded-t"
                    style={{ height: `${(week[series.key] / highest) * 75}%`, backgroundColor: series.color }}
                  />
                </span>
              ))}
            </li>
          );
        })}
      </ul>
      {/* only the ends are dated: thirteen dates do not fit a phone */}
      <div className="flex justify-between gap-2 text-body-xs-regular text-tertiary">
        <span>{trend.length > 0 ? dayLabel(trend[0].start) : ""}</span>
        <span>{trend.length > 0 ? dayLabel(trend[trend.length - 1].end) : ""}</span>
      </div>
    </div>
  );
};
