/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR, { useSWRConfig } from "swr";
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
// plane imports
import { PriorityIcon } from "@plane/blocks/icons";
import { DateSelect } from "@plane/blocks/property-select";
import { Select } from "@plane/blocks/select";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type {
  TWorkItemTemplate,
  TWorkItemTemplateApplied,
  TWorkItemTemplatePlan,
  TWorkItemTemplatePlanItem,
  TWorkItemTemplateStepChange,
} from "@plane/types";
import { cn, generateWorkItemLink, getDate, renderFormattedDate, renderFormattedPayloadDate } from "@plane/utils";
// components
import { MemberSelect } from "@/components/dropdowns/member/member-select";
import { ProjectSelect } from "@/components/dropdowns/project/project-select";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useMember } from "@/hooks/store/use-member";
import { useProject } from "@/hooks/store/use-project";
// services
import { WorkItemTemplateService } from "@/services/work-item-template.service";
// local imports
import { getApplyErrorKey, productTasksKey, templatesKey } from "./helper";
import { useCanCreateTasks } from "./use-can-create-tasks";

const service = new WorkItemTemplateService();

const ROW_GRID = "grid grid-cols-[1.25rem_minmax(10rem,1fr)_10rem_8.5rem_8.5rem] items-center gap-2";

type TChange = Omit<TWorkItemTemplateStepChange, "index">;
type TChanges = Record<number, TChange>;

const toDay = (date: Date | null) => (date ? renderFormattedPayloadDate(date) : undefined);

type TRowProps = {
  item: TWorkItemTemplatePlanItem;
  projectId: string;
  disabled: boolean;
  onChange: (change: TChange) => void;
};

const PlanRow = observer(function PlanRow({ item, projectId, disabled, onChange }: TRowProps) {
  const { t } = useTranslation();
  const { getUserDetails } = useMember();
  const start = getDate(item.start_date);
  const end = getDate(item.target_date);

  const warnings = item.warnings.map((warning) => {
    if (warning.code === "AFTER_PRODUCT_END")
      return t("work_item_template.apply.warnings.after_end", {
        date: renderFormattedDate(warning.product_target_date) ?? "",
      });
    const name = getUserDetails(warning.assignee_id)?.display_name;
    return name
      ? t("work_item_template.apply.warnings.assignee", { name })
      : t("work_item_template.apply.warnings.assignee_unknown");
  });

  return (
    <li className="border-b border-subtle py-1.5" data-plan-row>
      <div className={ROW_GRID}>
        <span className="text-caption-md-regular text-tertiary">{item.index + 1}</span>
        <span className="flex min-w-0 items-center gap-1.5 text-body-xs-regular text-primary">
          {item.priority !== "none" && <PriorityIcon priority={item.priority} className="size-3 shrink-0" />}
          <span className="truncate" title={item.name}>
            {item.name}
          </span>
        </span>
        <MemberSelect
          variant="select-md"
          projectId={projectId}
          value={item.assignee_id}
          onChange={(id) => onChange({ assignee_id: id || null })}
          clearable
          disabled={disabled}
          placeholder={t("work_item_template.step.assignee")}
        />
        <DateSelect
          variant="select-md"
          value={start ?? null}
          maxDate={end}
          onChange={(date) => onChange({ start_date: toDay(date) })}
          placeholder={t("work_item_template.apply.start")}
          disabled={disabled}
        />
        <DateSelect
          variant="select-md"
          value={end ?? null}
          minDate={start}
          onChange={(date) => onChange({ target_date: toDay(date) })}
          placeholder={t("work_item_template.apply.due")}
          disabled={disabled}
        />
      </div>
      {warnings.length > 0 && (
        <p className="pt-1 pl-7 text-caption-md-regular text-warning-primary" data-plan-warning>
          {warnings.join(". ")}
        </p>
      )}
    </li>
  );
});

const PlanWarnings = observer(function PlanWarnings({ plan }: { plan: TWorkItemTemplatePlan }) {
  const { t } = useTranslation();
  const { getUserDetails } = useMember();
  return plan.warnings.map((warning) => {
    let title = t("work_item_template.apply.warnings.closed");
    if (warning.code === "ALREADY_APPLIED") {
      const name = warning.applied_by ? getUserDetails(warning.applied_by)?.display_name : undefined;
      const date = renderFormattedDate(new Date(warning.applied_at)) ?? "";
      title = name
        ? t("work_item_template.apply.warnings.applied", { date, name })
        : t("work_item_template.apply.warnings.applied_unknown", { date });
    }
    return <Banner key={warning.code} placement="inline" variant="warning" size="sm" description={title} />;
  });
});

type Props = { workspaceSlug: string; projectId: string; productId: string; onClose: () => void };

/** Creates the tasks of a template for a product. The server counts the preview with the code that creates them. */
export const ApplyTemplateDialog = observer(function ApplyTemplateDialog(props: Props) {
  const { workspaceSlug, projectId, productId, onClose } = props;
  const { t } = useTranslation();
  const { mutate } = useSWRConfig();
  const canCreateTasks = useCanCreateTasks(workspaceSlug);
  const { getProjectById, joinedProjectIds } = useProject();
  const { fetchSubIssues, fetchRelations, fetchActivities } = useIssueDetail();
  // states
  const [template, setTemplate] = useState<TWorkItemTemplate | null>(null);
  const [targetId, setTargetId] = useState(projectId);
  const [startDate, setStartDate] = useState(() => renderFormattedPayloadDate(new Date()) ?? "");
  const [changes, setChanges] = useState<TChanges>({});
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [applied, setApplied] = useState<TWorkItemTemplateApplied | null>(null);
  // data
  const { data: templates, error: templatesError } = useSWR(templatesKey(workspaceSlug), () =>
    service.list(workspaceSlug)
  );
  const activeTemplates = templates?.filter((option) => option.is_active);
  const payload = template && {
    template_id: template.id,
    target_project_id: targetId,
    start_date: startDate,
    steps: Object.entries(changes).map(([index, change]) => Object.assign({ index: Number(index) }, change)),
  };
  const {
    data: plan,
    error: planError,
    isValidating,
    mutate: reloadPlan,
  } = useSWR(
    payload && !applied ? ["WORK_ITEM_TEMPLATE_PLAN", workspaceSlug, productId, JSON.stringify(payload)] : null,
    () => (payload ? service.preview(workspaceSlug, projectId, productId, payload) : undefined),
    // a refusal is an answer, so it is not asked again
    { keepPreviousData: true, shouldRetryOnError: false, revalidateOnFocus: false, refreshInterval: 0 }
  );
  // the previous rows stay while the same template is counted again
  const shownPlan = plan && plan.template_id === template?.id ? plan : undefined;
  const isReady = !!shownPlan && !isValidating && !planError;

  const chooseTemplate = (id: string) => {
    const next = activeTemplates?.find((option) => option.id === id);
    if (!next) return;
    const suggested = next.default_project_id;
    setTemplate(next);
    setChanges({});
    setTargetId(suggested && joinedProjectIds.includes(suggested) && canCreateTasks(suggested) ? suggested : projectId);
  };

  const chooseProject = (id: string | null) => {
    if (!id || id === targetId) return;
    setTargetId(id);
    // people chosen for one project may not be in another
    setChanges((current) =>
      Object.fromEntries(Object.entries(current).map(([index, { assignee_id: _, ...dates }]) => [index, dates]))
    );
  };

  const chooseStart = (date: Date | null) => {
    const day = toDay(date);
    if (!day || day === startDate) return;
    setStartDate(day);
    // dates set by hand belonged to the previous start
    setChanges((current) =>
      Object.fromEntries(
        Object.entries(current)
          .filter(([, change]) => "assignee_id" in change)
          .map(([index, { assignee_id }]) => [index, { assignee_id }])
      )
    );
  };

  const changeStep = (index: number, change: TChange) =>
    setChanges((current) => ({ ...current, [index]: { ...current[index], ...change } }));

  const handleSubmit = async () => {
    if (!payload || !shownPlan || !isReady || isSubmitting) return;
    setIsSubmitting(true);
    try {
      const result = await service.apply(workspaceSlug, projectId, productId, {
        ...payload,
        // exactly what is on the screen, even if the template has been edited since
        steps: shownPlan.items.map(({ index, assignee_id, start_date, target_date }) => ({
          index,
          assignee_id,
          start_date,
          target_date,
        })),
      });
      setApplied(result);
      const refresh =
        result.project_id === projectId
          ? fetchSubIssues(workspaceSlug, projectId, productId)
          : fetchRelations(workspaceSlug, projectId, productId);
      // the tasks exist by now: a failed refresh must not look like a failed creation
      void Promise.allSettled([
        refresh,
        fetchActivities(workspaceSlug, projectId, productId),
        mutate(productTasksKey(workspaceSlug, productId)),
      ]);
    } catch (error) {
      setToast({ type: "error", title: t("toast.error"), message: t(getApplyErrorKey(error)) });
      void reloadPlan();
    } finally {
      setIsSubmitting(false);
    }
  };

  const target = getProjectById(applied?.project_id ?? targetId);

  return (
    <Dialog open onOpenChange={(open) => !open && !isSubmitting && onClose()}>
      <DialogContent size={applied ? "md" : "lg"}>
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>
                {applied
                  ? t("work_item_template.apply.created", { count: applied.issues.length })
                  : t("work_item_template.apply.title")}
              </DialogTitle>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            {applied ? (
              <div className="flex flex-col gap-2" data-template-applied>
                <p className="text-body-xs-regular text-tertiary">
                  {t("work_item_template.apply.created_in", { project: target?.name ?? "" })}
                </p>
                <ul>
                  {applied.issues.map((issue) => (
                    <li key={issue.id}>
                      <Link
                        href={generateWorkItemLink({
                          workspaceSlug,
                          projectId: applied.project_id,
                          issueId: issue.id,
                          projectIdentifier: target?.identifier,
                          sequenceId: issue.sequence_id,
                        })}
                        target="_blank"
                        className="flex gap-2 rounded-md px-2 py-1.5 text-body-xs-regular hover:bg-layer-1"
                      >
                        <span className="shrink-0 text-tertiary">
                          {target?.identifier}-{issue.sequence_id}
                        </span>
                        <span className="min-w-0 flex-1 truncate text-primary">{issue.name}</span>
                        <span className="shrink-0 text-tertiary">
                          {renderFormattedDate(issue.start_date)} – {renderFormattedDate(issue.target_date)}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <div className="flex flex-col gap-4">
                <div className="grid gap-3 sm:grid-cols-3">
                  <div className="flex min-w-0 flex-col gap-1.5" data-apply-template>
                    <span className="text-body-xs-medium text-secondary">{t("work_item_template.apply.template")}</span>
                    <Select<TWorkItemTemplate>
                      getValues={() => activeTemplates ?? []}
                      value={template}
                      onChange={(id) => chooseTemplate(String(id))}
                      getOptionValue={(option) => option.id}
                      getOptionLabel={(option) => option.name}
                      placeholder={t("work_item_template.apply.select_template")}
                      disabled={isSubmitting || !activeTemplates?.length}
                    >
                      <Select.Trigger<TWorkItemTemplate> variant="select-md">
                        {(selected) => (
                          <span className="truncate">
                            {selected[0]?.name ?? t("work_item_template.apply.select_template")}
                          </span>
                        )}
                      </Select.Trigger>
                    </Select>
                  </div>
                  <div className="flex min-w-0 flex-col gap-1.5" data-apply-project>
                    <span className="text-body-xs-medium text-secondary">{t("work_item_template.apply.project")}</span>
                    <ProjectSelect
                      variant="select-md"
                      value={targetId}
                      onChange={chooseProject}
                      filterOption={canCreateTasks}
                      disabled={isSubmitting}
                    />
                  </div>
                  <div className="flex min-w-0 flex-col gap-1.5" data-apply-start>
                    <span className="text-body-xs-medium text-secondary">
                      {t("work_item_template.apply.start_date")}
                    </span>
                    <DateSelect
                      variant="select-md"
                      value={getDate(startDate) ?? null}
                      onChange={chooseStart}
                      disabled={isSubmitting}
                    />
                  </div>
                </div>
                {template && (
                  <p className="text-caption-md-regular text-tertiary">
                    {t(`work_item_template.apply.${targetId === projectId ? "same_project" : "other_project"}`)}
                    {shownPlan && !isValidating && shownPlan.start_date !== startDate && (
                      <>
                        {" "}
                        {t("work_item_template.apply.moved_start", {
                          date: renderFormattedDate(shownPlan.start_date) ?? "",
                        })}
                      </>
                    )}
                  </p>
                )}
                {planError && !isValidating ? (
                  <Banner
                    placement="inline"
                    variant="danger"
                    size="sm"
                    role="alert"
                    description={t(getApplyErrorKey(planError))}
                  />
                ) : (
                  shownPlan && <PlanWarnings plan={shownPlan} />
                )}
                {shownPlan ? (
                  <div className="overflow-x-auto">
                    <div className={cn("min-w-[44rem]", (isValidating || planError) && "opacity-60")}>
                      <div className={cn(ROW_GRID, "border-b border-subtle pb-1 text-caption-md-medium text-tertiary")}>
                        <span />
                        <span>{t("work_item_template.apply.task")}</span>
                        <span>{t("work_item_template.step.assignee")}</span>
                        <span>{t("work_item_template.apply.start")}</span>
                        <span>{t("work_item_template.apply.due")}</span>
                      </div>
                      <ol>
                        {shownPlan.items.map((item) => (
                          <PlanRow
                            key={item.index}
                            item={item}
                            projectId={targetId}
                            disabled={isSubmitting}
                            onChange={(change) => changeStep(item.index, change)}
                          />
                        ))}
                      </ol>
                    </div>
                  </div>
                ) : template ? (
                  !planError && (
                    <Loader className="flex flex-col gap-2">
                      <Loader.Item height="28px" width="100%" />
                      <Loader.Item height="28px" width="100%" />
                    </Loader>
                  )
                ) : (
                  <p className="py-6 text-center text-body-xs-regular text-tertiary">
                    {t(
                      templatesError && !templates
                        ? "something_went_wrong_please_try_again"
                        : activeTemplates && !activeTemplates.length
                          ? "work_item_template.apply.no_templates"
                          : "work_item_template.apply.choose"
                    )}
                  </p>
                )}
              </div>
            )}
          </DialogBody>
        </DialogMain>
        <DialogActions>
          {applied ? (
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              onClick={onClose}
              label={t("work_item_template.apply.done")}
            />
          ) : (
            <>
              <Button
                variant="secondary"
                size="md"
                stretch="auto"
                disabled={isSubmitting}
                onClick={onClose}
                label={t("cancel")}
              />
              <Button
                variant="primary"
                size="md"
                stretch="auto"
                loading={isSubmitting}
                disabled={!isReady}
                onClick={() => void handleSubmit()}
                label={
                  shownPlan
                    ? t("work_item_template.apply.submit", { count: shownPlan.items.length })
                    : t("work_item_template.apply.action")
                }
              />
            </>
          )}
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
});
