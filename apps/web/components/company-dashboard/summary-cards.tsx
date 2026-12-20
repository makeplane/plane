/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
// plane imports
import { useTranslation } from "@plane/i18n";
// components
import { TONE_CLASSES } from "@/components/home/home-project-report.helpers";
import type { TProgressTone } from "@/components/home/home-project-report.helpers";
// local imports
import { percentOf } from "./helpers";
import type { TCompanyDashboard } from "./service";
import { atRiskCount, averageProgress, openSeries, overdueMix, weekOverWeek } from "./summary";

const CARD_BASE = "flex min-w-0 flex-col gap-3 rounded-lg p-4";
/** How many of the latest weeks the delivery bars show. */
const DELIVERY_WEEKS = 8;

type TCardProps = { title: string; tone: TProgressTone; value: number; children: ReactNode };

/** One figure, its tone, and what stands beside it. */
const Card = ({ title, tone, value, children }: TCardProps) => (
  <section aria-label={title} className={`${CARD_BASE} ${TONE_CLASSES[tone].soft}`}>
    <div className="flex items-baseline justify-between gap-2">
      <h2 className="text-body-xs-regular text-secondary">{title}</h2>
    </div>
    <div className={`text-h3-semibold ${TONE_CLASSES[tone].text}`}>{value}</div>
    {children}
  </section>
);

/** Projects with overdue work against the rest, and the average progress. */
const ProjectsCard = ({ data }: { data: TCompanyDashboard }) => {
  const { t } = useTranslation();
  const total = data.projects.length;
  const atRisk = atRiskCount(data.projects);
  const progress = averageProgress(data.projects);
  const atRiskPercent = percentOf(atRisk, total) ?? 0;

  return (
    <Card title={t("company_dashboard.projects")} tone="info" value={data.summary.projects}>
      <div
        className="flex h-2 w-full overflow-hidden rounded-full bg-layer-1"
        role="img"
        aria-label={t("company_dashboard.card_at_risk", { count: atRisk })}
      >
        <span className={TONE_CLASSES.danger.fill} style={{ width: `${atRiskPercent}%` }} />
        <span className={TONE_CLASSES.success.fill} style={{ width: `${100 - atRiskPercent}%` }} />
      </div>
      <div className="flex flex-wrap justify-between gap-x-3 gap-y-1 text-body-xs-regular text-secondary">
        <span>{t("company_dashboard.card_at_risk", { count: atRisk })}</span>
        {progress !== null && <span>{t("company_dashboard.card_avg_progress", { percent: progress })}</span>}
      </div>
    </Card>
  );
};

/** The open work over the period, as a line that ends on today's count. */
const OpenCard = ({ data }: { data: TCompanyDashboard }) => {
  const { t } = useTranslation();
  const series = openSeries(data.summary.open, data.trend);
  const change = data.trend.reduce((sum, week) => sum + week.created - week.delivered, 0);
  const sentence =
    change > 0
      ? t("company_dashboard.card_open_up", { count: change })
      : change < 0
        ? t("company_dashboard.card_open_down", { count: -change })
        : t("company_dashboard.card_open_flat");
  const highest = Math.max(...series, 1);
  const lowest = Math.min(...series, 0);
  const span = Math.max(highest - lowest, 1);
  const points = series
    .map((value, index) => {
      const x = series.length > 1 ? (index / (series.length - 1)) * 100 : 50;
      const y = 30 - ((value - lowest) / span) * 28;
      return `${x.toFixed(2)},${y.toFixed(2)}`;
    })
    .join(" ");

  return (
    <Card title={t("company_dashboard.open")} tone="warning" value={data.summary.open}>
      {series.length > 1 && (
        <svg
          viewBox="0 0 100 32"
          preserveAspectRatio="none"
          className="h-8 w-full text-warning-primary"
          role="img"
          aria-label={t("company_dashboard.card_open_trend")}
        >
          <polyline
            points={points}
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            vectorEffect="non-scaling-stroke"
            strokeLinejoin="round"
          />
        </svg>
      )}
      <div className="text-body-xs-regular text-secondary">{sentence}</div>
    </Card>
  );
};

/** Deliveries of the latest weeks, with the last week against the one before. */
const DeliveredCard = ({ data }: { data: TCompanyDashboard }) => {
  const { t } = useTranslation();
  const weeks = data.trend.slice(-DELIVERY_WEEKS);
  const highest = Math.max(...weeks.map((week) => week.delivered), 1);
  const comparison = weekOverWeek(data.trend);
  const last = data.trend.length > 0 ? data.trend[data.trend.length - 1].delivered : 0;
  const sentence =
    comparison === null
      ? t("company_dashboard.card_last_week", { count: last })
      : comparison.direction === "up"
        ? t("company_dashboard.card_week_up", { count: comparison.count })
        : comparison.direction === "down"
          ? t("company_dashboard.card_week_down", { count: comparison.count })
          : t("company_dashboard.card_week_flat");

  return (
    <Card title={t("company_dashboard.delivered")} tone="success" value={data.summary.delivered}>
      {weeks.length > 0 && (
        <div className="flex h-8 items-end gap-1" role="img" aria-label={t("company_dashboard.card_delivered_trend")}>
          {weeks.map((week) => (
            <span
              key={week.end}
              className={`min-w-0 flex-1 rounded-t ${TONE_CLASSES.success.fill}`}
              style={{ height: `${Math.max((week.delivered / highest) * 100, 4)}%` }}
            />
          ))}
        </div>
      )}
      <div className="text-body-xs-regular text-secondary">{sentence}</div>
    </Card>
  );
};

/** Overdue work by how long it has been overdue, and its share of the open work. */
const OverdueCard = ({ data }: { data: TCompanyDashboard }) => {
  const { t } = useTranslation();
  const mix = overdueMix(data.overdue_age);
  const share = percentOf(data.summary.overdue, data.summary.open);
  const tone: TProgressTone = data.summary.overdue > 0 ? "danger" : "success";
  const partTone: Record<"week" | "month" | "older", string> = {
    week: "bg-danger-primary",
    month: "bg-warning-primary",
    older: "bg-layer-3",
  };

  return (
    <Card title={t("company_dashboard.overdue")} tone={tone} value={data.summary.overdue}>
      {mix.total > 0 && (
        <div
          className="flex h-2 w-full overflow-hidden rounded-full bg-layer-1"
          role="img"
          aria-label={t("company_dashboard.age_title")}
        >
          {mix.parts.map((part) => (
            <span key={part.key} className={partTone[part.key]} style={{ width: `${part.percent}%` }} />
          ))}
        </div>
      )}
      <div className="flex flex-wrap justify-between gap-x-3 gap-y-1 text-body-xs-regular text-secondary">
        <span>{share === null ? "—" : t("company_dashboard.card_overdue_share", { percent: share })}</span>
        {mix.parts.map((part) => (
          <span key={part.key}>
            {t(`company_dashboard.age_${part.key}`)}: {part.count}
          </span>
        ))}
      </div>
    </Card>
  );
};

export const SummaryCards = ({ data }: { data: TCompanyDashboard }) => (
  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
    <ProjectsCard data={data} />
    <OpenCard data={data} />
    <DeliveredCard data={data} />
    <OverdueCard data={data} />
  </div>
);
