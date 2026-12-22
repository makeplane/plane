/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { BarChart } from "@plane/blocks/charts/bar-chart";
import { PieChart } from "@plane/blocks/charts/pie-chart";
import { isRtlLanguage, useTranslation } from "@plane/i18n";
// local imports
import {
  LEVEL_CHART_COLORS,
  MODULE_LEVELS,
  STATUS_CHART_COLORS,
  TONE_CLASSES,
  clampPercent,
  PRIORITY_CHART_COLORS,
  moduleStatusKey,
  progressTone,
} from "./home-project-report.helpers";
import type { TProgressTone } from "./home-project-report.helpers";
import type { TModuleLevel, TModuleReportRow, TWorkItemPriorityRow } from "./home-project-report.service";

// ---------------------------------------------------------------------------
// colored stat widget
// ---------------------------------------------------------------------------

type TStatWidgetProps = {
  label: string;
  value: string;
  hint?: string;
  tone: TProgressTone;
};

/** A coloured tile with one figure. The colour follows the tone, so a low figure reads red and a done one green. */
export const StatWidget = ({ label, value, hint, tone }: TStatWidgetProps) => (
  <div className={`flex min-w-0 flex-col gap-1 rounded-md p-3 ${TONE_CLASSES[tone].soft}`}>
    <span className="truncate text-body-xs-regular text-secondary">{label}</span>
    <span className={`text-h5-semibold ${TONE_CLASSES[tone].text}`}>{value}</span>
    {hint && <span className="truncate text-body-xs-regular text-tertiary">{hint}</span>}
  </div>
);

// ---------------------------------------------------------------------------
// module status donut
// ---------------------------------------------------------------------------

type TStatusDonutProps = {
  counts: Record<string, number>;
  /** Colour of each key. The module statuses by default. */
  colors?: Record<string, string>;
  /** Translation key of the label of a key. The module statuses by default. */
  labelKey?: (key: string) => string;
  /** Translation key of the chart's accessible name. */
  titleKey?: string;
};

const moduleStatusLabelKey = (status: string) => `project_modules.status.${moduleStatusKey(status)}`;

/** Donut of a project's modules by status (or any counts by key), with a legend of the counts. */
export const StatusDonut = ({
  counts,
  colors = STATUS_CHART_COLORS,
  labelKey = moduleStatusLabelKey,
  titleKey = "home.project_report.chart.status_title",
}: TStatusDonutProps) => {
  const { t } = useTranslation();
  const total = Object.values(counts).reduce((sum, count) => sum + count, 0);
  // empty groups stay in the list below but take no room in the pie
  const slices = Object.entries(counts).filter(([, count]) => count > 0);

  return (
    <div className="flex items-center gap-4">
      <PieChart
        className="size-40 shrink-0"
        dataKey="value"
        data={slices.map(([key, count]) => ({
          id: key,
          key,
          value: count,
          name: t(labelKey(key)),
          color: colors[key],
        }))}
        cells={slices.map(([key]) => ({ key, fill: colors[key] ?? "#9ca3af" }))}
        margin={{ top: 0, right: 0, bottom: 0, left: 0 }}
        innerRadius="60%"
        paddingAngle={slices.length > 1 ? 3 : 0}
        cornerRadius={3}
        showTooltip
        tooltipLabel={t(titleKey)}
        showLabel={false}
        centerLabel={{ text: total, fill: "var(--text-color-primary)", className: "text-h5-semibold" }}
      />
      <ul className="flex min-w-0 flex-1 flex-col gap-1">
        {Object.entries(counts).map(([status, count]) => (
          <li key={status} className="flex items-center justify-between gap-2 text-body-xs-regular text-secondary">
            <span className="flex min-w-0 items-center gap-2">
              <span
                className="h-2 w-2 shrink-0 rounded-full"
                style={{ backgroundColor: colors[status] ?? "#9ca3af" }}
              />
              <span className="truncate">{t(labelKey(status))}</span>
            </span>
            <span className="text-primary">{count}</span>
          </li>
        ))}
      </ul>
    </div>
  );
};

// ---------------------------------------------------------------------------
// level progress bars
// ---------------------------------------------------------------------------

const averageProgress = (rows: TModuleReportRow[]): number =>
  rows.length === 0 ? 0 : clampPercent(rows.reduce((sum, row) => sum + row.progress, 0) / rows.length);

type TLevelChartProps = {
  groups: Record<TModuleLevel, TModuleReportRow[]>;
};

type TProgressBarDatum = { key: string; name: string; progress: number };

/** Horizontal bars of progress, 0 to 100 percent, one bar per datum, each in its own colour. */
const ProgressBars = ({ data, colors }: { data: TProgressBarDatum[]; colors: Record<string, string> }) => {
  const { t, currentLocale } = useTranslation();
  return (
    <BarChart
      className="h-[200px] w-full"
      orientation="horizontal"
      reversed={isRtlLanguage(currentLocale)}
      data={data}
      bars={[
        {
          key: "progress",
          label: t("home.project_report.widgets.progress"),
          stackId: "progress",
          fill: (payload: { key: string }) => colors[payload.key] ?? "#9ca3af",
          textClassName: "",
          showPercentage: false,
        },
      ]}
      xAxis={{ key: "name", width: 110 }}
      yAxis={{ key: "progress", domain: [0, 100] }}
      margin={{ top: 4, right: 8, bottom: 4, left: 8 }}
      barSize={14}
    />
  );
};

/** One bar per module level: the average progress of its modules, in the level's colour. */
export const LevelChart = ({ groups }: TLevelChartProps) => {
  const { t } = useTranslation();
  return (
    <ProgressBars
      colors={LEVEL_CHART_COLORS}
      data={MODULE_LEVELS.map((level) => ({
        key: level,
        name: `${t(`home.project_report.level.${level}`)} (${groups[level].length})`,
        progress: averageProgress(groups[level]),
      }))}
    />
  );
};

// ---------------------------------------------------------------------------
// work item progress by priority
// ---------------------------------------------------------------------------

/** One bar per priority: the share of its work items that are done, in the priority's colour. */
export const PriorityChart = ({ rows }: { rows: TWorkItemPriorityRow[] }) => {
  const { t } = useTranslation();
  return (
    <ProgressBars
      colors={PRIORITY_CHART_COLORS}
      data={rows.map((row) => ({
        key: row.priority,
        name: `${t(row.priority)} (${row.work_items})`,
        progress: clampPercent(row.progress),
      }))}
    />
  );
};

// ---------------------------------------------------------------------------
// coloured module bar
// ---------------------------------------------------------------------------

/** A progress bar coloured by how far the figure has got. */
export const ToneBar = ({ percent, tone = progressTone(percent) }: { percent: number; tone?: TProgressTone }) => (
  <div className="h-1.5 w-full overflow-hidden rounded-full bg-layer-2">
    <div className={`h-full rounded-full ${TONE_CLASSES[tone].fill}`} style={{ width: `${clampPercent(percent)}%` }} />
  </div>
);
