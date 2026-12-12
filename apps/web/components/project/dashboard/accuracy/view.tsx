/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import Link from "next/link";
// plane imports
import { useTranslation } from "@plane/i18n";
import { formatEstimateValue, generateWorkItemLink } from "@plane/utils";
// components
import { progressTone } from "@/components/home/home-project-report.helpers";
import { StatWidget } from "@/components/home/home-project-report-charts";
// local imports
import type { TAccuracyMiss, TAccuracyReport, TAccuracyValueRow, TEstimateAccuracy } from "./service";

/** Under the estimate, on it, over it: two poles around a neutral middle. */
const VERDICTS = ["under", "accurate", "over"] as const;
const VERDICT_COLORS = { under: "#6366f1", accurate: "#9ca3af", over: "#f59e0b" };
const SMALL_SAMPLE = 5;

/** A change with its sign, kept left to right so the sign does not move in a right-to-left page. */
const signed = (percent: number): string => `\u200E${percent > 0 ? "+" : ""}${percent}%`;

/** Writes a stored value with the unit or currency of its attribute. */
type TFormat = (value: string) => string;

type TValueRowProps = {
  row: TAccuracyValueRow;
  format: TFormat;
  /** One width for every row, so the bars start in line. */
  labelWidth: string;
};

/** One bar per estimated value: the share of its work items under, on and over the estimate. */
const ValueRow = ({ row, format, labelWidth }: TValueRowProps) => {
  const { t } = useTranslation();
  const counts = VERDICTS.map((verdict) => `${t(`project_dashboard.accuracy.${verdict}`)}: ${row[verdict]}`);

  const label = format(row.label);

  return (
    <li className="flex flex-col gap-1">
      <div className="flex items-center gap-3">
        <span className="shrink-0 text-body-xs-semibold text-primary" style={{ width: labelWidth }}>
          {label}
        </span>
        <div className="flex h-2 min-w-0 flex-1 gap-0.5" role="img" aria-label={`${label}: ${counts.join(", ")}`}>
          {VERDICTS.filter((verdict) => row[verdict] > 0).map((verdict) => (
            <div
              key={verdict}
              className="h-full rounded-sm"
              style={{ flexGrow: row[verdict], flexBasis: 0, backgroundColor: VERDICT_COLORS[verdict] }}
              title={`${t(`project_dashboard.accuracy.${verdict}`)}: ${row[verdict]}`}
            />
          ))}
        </div>
      </div>
      <div
        className="flex flex-wrap gap-x-3 text-body-xs-regular text-tertiary"
        style={{ paddingInlineStart: `calc(${labelWidth} + 0.75rem)` }}
      >
        <span>{t("project_dashboard.accuracy.row", { count: row.items })}</span>
        {row.average_spend !== null && (
          <span>{t("project_dashboard.accuracy.average", { value: format(String(row.average_spend)) })}</span>
        )}
        <span>{counts.join(" · ")}</span>
      </div>
    </li>
  );
};

type TMissRowProps = {
  miss: TAccuracyMiss;
  href: string;
  identifier: string;
  format: TFormat;
};

const MissRow = ({ miss, href, identifier, format }: TMissRowProps) => {
  const { t } = useTranslation();
  return (
    <li>
      <Link
        href={href}
        className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md px-2 py-1.5 text-body-xs-regular hover:bg-layer-1-hover"
      >
        <span className="shrink-0 text-tertiary">{identifier}</span>
        <span className="min-w-32 flex-1 truncate text-primary">{miss.name}</span>
        <span className="text-secondary">
          {t("project_dashboard.accuracy.estimated_spent", {
            estimate: format(miss.estimate),
            spend: format(miss.spend),
          })}
        </span>
        <span className="shrink-0 font-medium text-primary">
          {miss.deviation_percent !== null
            ? signed(miss.deviation_percent)
            : t("project_dashboard.accuracy.steps", { count: miss.steps ?? 0 })}
        </span>
      </Link>
    </li>
  );
};

type TEstimateAccuracyViewProps = {
  workspaceSlug: string;
  projectId: string;
  data: TEstimateAccuracy;
};

export const EstimateAccuracyView = ({ workspaceSlug, projectId, data }: TEstimateAccuracyViewProps) => {
  const { t } = useTranslation();

  if (!data.visible)
    return <div className="text-body-xs-regular text-tertiary">{t("project_dashboard.accuracy.cost_hidden")}</div>;
  if (!data.report) return null;

  const report: TAccuracyReport = data.report;
  const coverage = (
    <div className="text-body-xs-regular text-tertiary">
      {t("project_dashboard.accuracy.measured", {
        measured: report.measured,
        completed: report.completed,
        withoutEstimate: report.without_estimate,
        withoutSpend: report.without_spend,
      })}
    </div>
  );

  if (report.measured === 0)
    return (
      <div className="flex flex-col gap-1">
        <div className="text-body-sm-regular text-secondary">{t("project_dashboard.accuracy.no_data")}</div>
        {coverage}
      </div>
    );

  const accuratePercent = report.accurate_percent ?? 0;
  const attribute = data.attributes.find((option) => option.id === data.selected_attribute_id);
  const format: TFormat = (value) => formatEstimateValue(value, attribute);
  // as wide as the longest value, with room for the wider digits of a bold face
  const labelWidth = `${Math.max(5, ...report.by_estimate.map((row) => format(row.label).length + 1))}ch`;

  return (
    <div className="flex flex-col gap-4">
      <div
        className={`grid grid-cols-2 gap-3 ${report.total_deviation_percent === null ? "md:grid-cols-3" : "md:grid-cols-4"}`}
      >
        <StatWidget
          label={t("project_dashboard.accuracy.accurate")}
          value={`${accuratePercent}%`}
          tone={progressTone(accuratePercent)}
        />
        {report.total_deviation_percent !== null && (
          <StatWidget
            label={t("project_dashboard.accuracy.deviation")}
            value={signed(report.total_deviation_percent)}
            tone="info"
          />
        )}
        <div className="flex min-w-0 flex-col" data-testid="accuracy-over">
          <StatWidget
            label={t("project_dashboard.accuracy.over")}
            value={String(report.over)}
            tone={report.over > 0 ? "warning" : "success"}
          />
        </div>
        <div className="flex min-w-0 flex-col" data-testid="accuracy-under">
          <StatWidget label={t("project_dashboard.accuracy.under")} value={String(report.under)} tone="info" />
        </div>
      </div>
      {report.measured < SMALL_SAMPLE && (
        <div className="text-body-xs-regular text-secondary">{t("project_dashboard.accuracy.small_sample")}</div>
      )}

      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-body-xs-semibold text-secondary">{t("project_dashboard.accuracy.by_value")}</div>
          <ul className="flex flex-wrap gap-3 text-body-xs-regular text-secondary">
            {VERDICTS.map((verdict) => (
              <li key={verdict} className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full" style={{ backgroundColor: VERDICT_COLORS[verdict] }} />
                {t(`project_dashboard.accuracy.${verdict}`)}
              </li>
            ))}
          </ul>
        </div>
        <ul className="flex flex-col gap-2.5">
          {report.by_estimate.map((row) => (
            <ValueRow key={row.label} row={row} format={format} labelWidth={labelWidth} />
          ))}
        </ul>
      </div>

      {report.largest_misses.length > 0 && (
        <div className="flex flex-col gap-1">
          <div className="text-body-xs-semibold text-secondary">{t("project_dashboard.accuracy.largest")}</div>
          <ul className="flex flex-col">
            {report.largest_misses.map((miss) => (
              <MissRow
                key={miss.id}
                miss={miss}
                format={format}
                identifier={`${data.project_identifier}-${miss.sequence_id}`}
                href={generateWorkItemLink({
                  workspaceSlug,
                  projectId,
                  issueId: miss.id,
                  projectIdentifier: data.project_identifier,
                  sequenceId: miss.sequence_id,
                })}
              />
            ))}
          </ul>
        </div>
      )}
      {coverage}
    </div>
  );
};
