/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { useTranslation } from "@plane/i18n";
import { Logo } from "@plane/blocks/emoji-icon-picker";
import { Select } from "@plane/blocks/select";
import { formatEstimateValue } from "@plane/utils";
// hooks
import { useProject } from "@/hooks/store/use-project";
// local imports
import {
  MODULE_LEVELS,
  groupModulesByLevel,
  moduleStatusKey,
  progressTone,
  STATE_GROUP_CHART_COLORS,
  TONE_CLASSES,
} from "./home-project-report.helpers";
import type { TProgressTone } from "./home-project-report.helpers";
import { LevelChart, PriorityChart, StatWidget, StatusDonut, ToneBar } from "./home-project-report-charts";
import type { TModuleReportRow, TProgressFigures, TProjectAttribute } from "./home-project-report.service";
import { HomeProjectReportService, WORK_ITEMS_ATTRIBUTE_TYPE } from "./home-project-report.service";

const reportService = new HomeProjectReportService();

const formatAmount = (value: number): string => String(Math.round(value * 100) / 100);

/** Done and total of an attribute. A cost is money, so it says which currency it is in. */
const formatDone = (done: number, total: number, attribute: TProjectAttribute | null) => {
  if (attribute?.type !== "cost") return { done: formatAmount(done), total: formatAmount(total) };
  return {
    done: Number(formatAmount(done)).toLocaleString("en-US"),
    total: formatEstimateValue(formatAmount(total), attribute),
  };
};

const percentOf = (done: number, total: number): number => (total > 0 ? Math.round((done / total) * 100) : 0);

/** Tone of a module's figure. A module with no work items has nothing to be late on, so it stays neutral. */
const moduleTone = (module: TModuleReportRow): TProgressTone =>
  module.work_items > 0 ? progressTone(module.progress) : "info";

type TFiguresLineProps = {
  figures: TProgressFigures;
  valueAvailable: boolean;
  attribute: TProjectAttribute | null;
};

/** Work items done, and value done when the attribute has a value here. */
const FiguresLine = ({ figures, valueAvailable, attribute }: TFiguresLineProps) => {
  const { t } = useTranslation();
  const showValue = valueAvailable && figures.value !== null && figures.done_value !== null;
  return (
    <div className="flex flex-wrap items-center gap-x-3 text-body-xs-regular text-tertiary">
      <span>
        {t("home.project_report.work_items_done", { done: figures.done_work_items, total: figures.work_items })}
      </span>
      {showValue && (
        <span>
          {t("home.project_report.value_done", formatDone(figures.done_value ?? 0, figures.value ?? 0, attribute))}
        </span>
      )}
    </div>
  );
};

/** A project to choose from in the header of the report. */
export type TReportProject = { id: string; name: string };

type TProjectReportCardProps = {
  workspaceSlug: string;
  projectId: string;
  /** The projects the header's select offers. With fewer than two the header just names the project. */
  projects?: TReportProject[];
  onProjectChange?: (projectId: string) => void;
  /** "embedded" is for a page that already names the project and shows its summary figures. */
  variant?: "card" | "embedded";
};

export const HomeProjectReportCard = observer(function HomeProjectReportCard(props: TProjectReportCardProps) {
  const { workspaceSlug, projectId, projects = [], onProjectChange, variant = "card" } = props;
  const isEmbedded = variant === "embedded";
  // hooks
  const { t } = useTranslation();
  const { getProjectById } = useProject();
  // state
  const [selectedEstimateId, setSelectedEstimateId] = useState<string | undefined>(undefined);
  // derived values
  const project = getProjectById(projectId);

  const { data: report, isLoading } = useSWR(
    workspaceSlug && projectId
      ? `HOME_PROJECT_REPORT_${workspaceSlug}_${projectId}_${selectedEstimateId ?? "primary"}`
      : null,
    () => reportService.moduleReport(workspaceSlug, projectId, selectedEstimateId),
    // embedded, it sits under live figures, so a revisit must not show an old report
    { revalidateIfStale: isEmbedded, revalidateOnFocus: false }
  );

  if (!project) return null;

  const attributes: TProjectAttribute[] = report?.attributes ?? [];
  const selectedAttribute = attributes.find((attribute) => attribute.id === report?.selected_attribute_id) ?? null;
  const valueAvailable = report?.value_available ?? false;
  const groups = groupModulesByLevel(report?.modules ?? []);
  // the work items count is named in the user's language; an estimate keeps its own name
  const attributeLabel = (attribute: TProjectAttribute | null): string =>
    attribute?.type === WORK_ITEMS_ATTRIBUTE_TYPE ? t("common.work_items") : (attribute?.name ?? "");

  return (
    <div className="flex flex-col gap-4 rounded-lg border border-subtle bg-layer-1 p-4">
      <div className="flex items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2">
          {isEmbedded ? (
            <span className="truncate text-body-sm-semibold text-primary">
              {t("home.project_report.widgets.modules")}
            </span>
          ) : (
            <>
              <h2 className="shrink-0 text-body-md-semibold text-primary">{t("home.project_report.title")}</h2>
              <Logo logo={project.logo_props} size={16} />
              {projects.length > 1 && onProjectChange ? (
                <Select<TReportProject>
                  getValues={() => projects}
                  value={projects.find((option) => option.id === projectId) ?? null}
                  onChange={(value) => value && onProjectChange(String(value))}
                  getOptionValue={(option) => option.id}
                  getOptionLabel={(option) => option.name}
                  pinSelected={false}
                >
                  <Select.Trigger variant="select-md" className="w-auto min-w-0">
                    <span className="truncate text-body-sm-semibold">{project.name}</span>
                  </Select.Trigger>
                </Select>
              ) : (
                <span className="truncate text-body-sm-semibold text-primary">{project.name}</span>
              )}
            </>
          )}
        </div>
        {attributes.length > 0 && (
          <div className="flex shrink-0 items-center gap-2">
            <span className="text-body-xs-regular text-tertiary">{t("home.project_report.attribute")}</span>
            <Select<TProjectAttribute>
              getValues={() => attributes}
              value={selectedAttribute}
              onChange={(value) => setSelectedEstimateId(value ? String(value) : undefined)}
              getOptionValue={(option) => option.id}
              getOptionLabel={(option) => attributeLabel(option)}
              showSearch={false}
              pinSelected={false}
            >
              <Select.Trigger variant="select-md" className="w-auto">
                <span>{attributeLabel(selectedAttribute)}</span>
              </Select.Trigger>
            </Select>
          </div>
        )}
      </div>

      {isLoading || !report ? (
        <div className="text-body-xs-regular text-tertiary">{t("common.loading")}</div>
      ) : attributes.length === 0 ? (
        <div className="text-body-xs-regular text-tertiary">{t("home.project_report.no_attributes")}</div>
      ) : (
        <>
          {!isEmbedded && (
            <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <StatWidget
                label={t("home.project_report.widgets.progress")}
                value={`${report.project.progress}%`}
                hint={t("home.project_report.widgets.progress_hint")}
                tone={report.project.work_items > 0 ? progressTone(report.project.progress) : "info"}
              />
              <StatWidget
                label={t("home.project_report.widgets.work_items")}
                value={`${report.project.done_work_items}/${report.project.work_items}`}
                hint={t("home.project_report.widgets.work_items_hint")}
                tone={
                  report.project.work_items > 0
                    ? progressTone(percentOf(report.project.done_work_items, report.project.work_items))
                    : "info"
                }
              />
              {valueAvailable && report.project.value !== null ? (
                <StatWidget
                  label={t("home.project_report.widgets.value")}
                  value={Object.values(
                    formatDone(report.project.done_value ?? 0, report.project.value, selectedAttribute)
                  ).join("/")}
                  hint={attributeLabel(selectedAttribute)}
                  tone={
                    report.project.value && report.project.value > 0 ? progressTone(report.project.progress) : "info"
                  }
                />
              ) : (
                <StatWidget
                  label={t("home.project_report.widgets.value")}
                  value={t("home.project_report.widgets.no_value")}
                  hint={attributeLabel(selectedAttribute)}
                  tone="warning"
                />
              )}
              <StatWidget
                label={t("home.project_report.widgets.modules")}
                value={String(report.modules.length)}
                hint={t("home.project_report.widgets.modules_hint", {
                  count: report.module_status.completed ?? 0,
                })}
                tone={report.module_status.completed > 0 ? "success" : "info"}
              />
            </section>
          )}

          <section className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="flex flex-col gap-3 rounded-md border border-subtle bg-surface-1 p-3">
              <div className="text-body-xs-semibold text-secondary">{t("home.project_report.chart.status_title")}</div>
              <StatusDonut counts={report.module_status} />
            </div>
            <div className="flex flex-col gap-3 rounded-md border border-subtle bg-surface-1 p-3">
              <div className="text-body-xs-semibold text-secondary">{t("home.project_report.chart.level_title")}</div>
              <LevelChart groups={groups} />
            </div>
          </section>

          {report.work_item_status && report.work_item_priority && (
            <section className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div className="flex flex-col gap-3 rounded-md border border-subtle bg-surface-1 p-3">
                <div className="text-body-xs-semibold text-secondary">
                  {t("home.project_report.chart.work_item_status_title")}
                </div>
                <StatusDonut
                  counts={report.work_item_status}
                  colors={STATE_GROUP_CHART_COLORS}
                  labelKey={(group) => `workspace_projects.state.${group}`}
                  titleKey="home.project_report.chart.work_item_status_title"
                />
              </div>
              <div className="flex flex-col gap-3 rounded-md border border-subtle bg-surface-1 p-3">
                <div className="text-body-xs-semibold text-secondary">
                  {t("home.project_report.chart.work_item_priority_title")}
                </div>
                <PriorityChart rows={report.work_item_priority} />
              </div>
            </section>
          )}

          {/* the Home page keeps to the charts; the project page lists the modules */}
          {isEmbedded && (
            <section className="flex flex-col gap-3">
              <div className="text-body-xs-semibold text-secondary">{t("home.project_report.modules_by_level")}</div>
              {MODULE_LEVELS.map((level) => (
                <div key={level} className="flex flex-col gap-2">
                  <div className="text-body-xs-semibold text-primary">
                    {t(`home.project_report.level.${level}`)} ({groups[level].length})
                  </div>
                  {groups[level].length === 0 ? (
                    <div className="text-body-xs-regular text-tertiary">{t("home.project_report.no_modules")}</div>
                  ) : (
                    groups[level].map((module: TModuleReportRow) => (
                      <div
                        key={module.id}
                        className="flex flex-col gap-1 rounded-md px-2 py-1.5 hover:bg-layer-1-hover"
                      >
                        <div className="flex items-center justify-between gap-3">
                          <span className="truncate text-body-xs-regular text-primary">{module.name}</span>
                          <span className="flex shrink-0 items-center gap-2 text-body-xs-regular">
                            <span className="text-tertiary">
                              {t(`project_modules.status.${moduleStatusKey(module.status)}`)}
                            </span>
                            <span
                              className={`rounded px-1.5 py-0.5 ${TONE_CLASSES[moduleTone(module)].soft} ${TONE_CLASSES[moduleTone(module)].text}`}
                            >
                              {module.progress}%
                            </span>
                          </span>
                        </div>
                        <ToneBar percent={module.progress} tone={moduleTone(module)} />
                        <FiguresLine figures={module} valueAvailable={valueAvailable} attribute={selectedAttribute} />
                      </div>
                    ))
                  )}
                </div>
              ))}
            </section>
          )}
        </>
      )}
    </div>
  );
});
