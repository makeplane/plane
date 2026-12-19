/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
// local imports
import {
  LEVEL_CHART_COLORS,
  MODULE_LEVELS,
  STATUS_CHART_COLORS,
  TONE_CLASSES,
  clampPercent,
  donutArcs,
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

const DONUT_RADIUS = 40;
const DONUT_STROKE = 14;
const DONUT_CIRCUMFERENCE = 2 * Math.PI * DONUT_RADIUS;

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
  const arcs = donutArcs(counts, colors, DONUT_CIRCUMFERENCE);

  return (
    <div className="flex items-center gap-4">
      <svg viewBox="0 0 100 100" className="h-24 w-24 shrink-0" role="img" aria-label={t(titleKey)}>
        <circle
          cx="50"
          cy="50"
          r={DONUT_RADIUS}
          fill="none"
          stroke="currentColor"
          strokeWidth={DONUT_STROKE}
          className="text-layer-2"
        />
        {arcs.map((arc) => (
          <circle
            key={arc.key}
            cx="50"
            cy="50"
            r={DONUT_RADIUS}
            fill="none"
            stroke={arc.color}
            strokeWidth={DONUT_STROKE}
            strokeDasharray={`${arc.dash} ${DONUT_CIRCUMFERENCE - arc.dash}`}
            strokeDashoffset={arc.offset}
            transform="rotate(-90 50 50)"
          />
        ))}
        <text x="50" y="54" textAnchor="middle" className="fill-primary text-[14px] font-semibold">
          {total}
        </text>
      </svg>
      <ul className="flex min-w-0 flex-1 flex-col gap-1">
        {Object.entries(counts).map(([status, count]) => (
          <li key={status} className="flex items-center justify-between gap-2 text-body-xs-regular text-secondary">
            <span className="flex min-w-0 items-center gap-2">
              <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: colors[status] }} />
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

/** One bar per module level: the average progress of its modules, in the level's colour. */
export const LevelChart = ({ groups }: TLevelChartProps) => {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col gap-3">
      {MODULE_LEVELS.map((level) => {
        const rows = groups[level];
        const percent = averageProgress(rows);
        return (
          <div key={level} className="flex flex-col gap-1">
            <div className="flex items-center justify-between gap-2 text-body-xs-regular">
              <span className="flex items-center gap-2 text-primary">
                <span className="h-2 w-2 rounded-full" style={{ backgroundColor: LEVEL_CHART_COLORS[level] }} />
                {t(`home.project_report.level.${level}`)}
              </span>
              <span className="text-tertiary">
                {t("home.project_report.chart.modules_count", { count: rows.length })} · {percent}%
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-layer-2">
              <div
                className="h-full rounded-full"
                style={{ width: `${percent}%`, backgroundColor: LEVEL_CHART_COLORS[level] }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
};

// ---------------------------------------------------------------------------
// work item progress by priority
// ---------------------------------------------------------------------------

/** One bar per priority: the share of its work items that are done, in the priority's colour. */
export const PriorityChart = ({ rows }: { rows: TWorkItemPriorityRow[] }) => {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col gap-3">
      {rows.map((row) => (
        <div key={row.priority} className="flex flex-col gap-1">
          <div className="flex items-center justify-between gap-2 text-body-xs-regular">
            <span className="flex items-center gap-2 text-primary">
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: PRIORITY_CHART_COLORS[row.priority] }} />
              {t(row.priority)}
            </span>
            <span className="text-tertiary">
              {t("home.project_report.chart.work_items_count", { count: row.work_items })} · {row.progress}%
            </span>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-layer-2">
            <div
              className="h-full rounded-full"
              style={{ width: `${clampPercent(row.progress)}%`, backgroundColor: PRIORITY_CHART_COLORS[row.priority] }}
            />
          </div>
        </div>
      ))}
    </div>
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
