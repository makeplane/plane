/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Button } from "@makeplane/propel/components/button";
// plane imports
import { useTranslation } from "@plane/i18n";
// components
import { donutArcs, progressTone } from "@/components/home/home-project-report.helpers";
import { StatWidget } from "@/components/home/home-project-report-charts";
import { FEATURE_NOT_IN_PLAN_CODE } from "@/components/teams/team-errors";
// local imports
import { PRIORITIES, PRIORITY_CHART_COLORS, STATE_CHART_COLORS, STATE_GROUPS } from "./helpers";
import type { TProjectDashboard } from "./service";

const DONUT_RADIUS = 40;
const DONUT_STROKE = 14;
const DONUT_CIRCUMFERENCE = 2 * Math.PI * DONUT_RADIUS;
/** Surface gap between neighbouring slices. */
const DONUT_GAP = 2;

/** Donut of the work items by state group; the legend carries the name and count of each group. */
const StateChart = ({ data }: { data: TProjectDashboard }) => {
  const { t } = useTranslation();
  const counts = Object.fromEntries(STATE_GROUPS.map((group) => [group, data[group]]));
  const arcs = donutArcs(counts, STATE_CHART_COLORS, DONUT_CIRCUMFERENCE);
  const gap = arcs.length > 1 ? DONUT_GAP : 0;

  return (
    <div className="flex flex-wrap items-center justify-center gap-4">
      <svg
        viewBox="0 0 100 100"
        className="h-32 w-32 shrink-0"
        role="img"
        aria-label={t("project_dashboard.status_title")}
      >
        {arcs.map((arc) => {
          const dash = Math.max(arc.dash - gap, 0.5);
          return (
            <circle
              key={arc.key}
              cx="50"
              cy="50"
              r={DONUT_RADIUS}
              fill="none"
              stroke={arc.color}
              strokeWidth={DONUT_STROKE}
              strokeDasharray={`${dash} ${DONUT_CIRCUMFERENCE - dash}`}
              strokeDashoffset={arc.offset}
              transform="rotate(-90 50 50)"
            >
              <title>{`${t(`workspace_projects.state.${arc.key}`)}: ${arc.count}`}</title>
            </circle>
          );
        })}
        <text x="50" y="55" textAnchor="middle" className="fill-primary text-[14px] font-semibold">
          {data.total}
        </text>
      </svg>
      {/* too narrow for the names beside the donut, the legend wraps under it */}
      <ul className="flex min-w-36 flex-1 flex-col gap-1.5">
        {STATE_GROUPS.map((group) => (
          <li key={group} className="flex items-center justify-between gap-2 text-body-xs-regular text-secondary">
            <span className="flex min-w-0 items-center gap-2">
              <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: STATE_CHART_COLORS[group] }} />
              <span className="truncate">{t(`workspace_projects.state.${group}`)}</span>
            </span>
            <span className="text-primary">{data[group]}</span>
          </li>
        ))}
      </ul>
    </div>
  );
};

/** One bar per priority: its share of the project's work items. */
const PriorityChart = ({ data }: { data: TProjectDashboard }) => {
  const { t } = useTranslation();
  return (
    <ul className="flex flex-col gap-2.5">
      {PRIORITIES.map((priority) => (
        <li key={priority} className="flex flex-col gap-1">
          <div className="flex items-center justify-between gap-2 text-body-xs-regular">
            <span className="text-secondary">{t(priority)}</span>
            <span className="text-primary">{data.priority[priority]}</span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-layer-2">
            <div
              className="h-full rounded-full"
              style={{
                width: `${(data.priority[priority] / data.total) * 100}%`,
                backgroundColor: PRIORITY_CHART_COLORS[priority],
              }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
};

type TProjectDashboardViewProps = {
  data?: TProjectDashboard;
  isLoading: boolean;
  error?: unknown;
  onRetry: () => void;
};

export const ProjectDashboardView = ({ data, isLoading, error, onRetry }: TProjectDashboardViewProps) => {
  const { t } = useTranslation();

  if (!data) {
    // an error that is already known stays on screen while SWR retries in the background
    if (!error)
      return (
        <div role="status" className="text-body-xs-regular text-tertiary">
          {t("common.loading")}
        </div>
      );
    if ((error as { code?: string }).code === FEATURE_NOT_IN_PLAN_CODE)
      return <div className="text-body-sm-regular text-secondary">{t("project_dashboard.not_in_plan")}</div>;
    return (
      <div className="flex flex-col items-start gap-3">
        <div className="text-body-sm-regular text-secondary">{t("project_dashboard.error")}</div>
        <Button
          variant="secondary"
          size="sm"
          stretch="auto"
          label={t("project_dashboard.retry")}
          disabled={isLoading}
          onClick={onRetry}
        />
      </div>
    );
  }

  // with every item cancelled there is no work to be behind on, so the figure stays neutral
  const hasCountableWork = data.total > data.cancelled;

  return (
    <div className="flex flex-col gap-4">
      <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatWidget
          label={t("project_dashboard.progress")}
          value={`${data.progress}%`}
          tone={hasCountableWork ? progressTone(data.progress) : "info"}
        />
        <StatWidget label={t("project_dashboard.total")} value={String(data.total)} tone="info" />
        <StatWidget label={t("project_dashboard.in_progress")} value={String(data.started)} tone="warning" />
        <StatWidget
          label={t("project_dashboard.overdue")}
          value={String(data.overdue)}
          tone={data.overdue > 0 ? "danger" : "success"}
        />
      </section>
      {data.total === 0 ? (
        <div className="text-body-sm-regular text-tertiary">{t("project_dashboard.empty")}</div>
      ) : (
        <section className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="flex flex-col gap-3 rounded-lg border border-subtle bg-surface-1 p-4">
            <div className="text-body-xs-semibold text-secondary">{t("project_dashboard.status_title")}</div>
            <StateChart data={data} />
          </div>
          <div className="flex flex-col gap-3 rounded-lg border border-subtle bg-surface-1 p-4">
            <div className="text-body-xs-semibold text-secondary">{t("project_dashboard.priority_title")}</div>
            <PriorityChart data={data} />
          </div>
        </section>
      )}
    </div>
  );
};
