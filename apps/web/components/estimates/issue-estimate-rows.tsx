/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import { EEstimateSystem } from "@plane/types";
import { cn, formatEstimateValue } from "@plane/utils";
// components
import { EstimateSelect } from "@/components/dropdowns/estimate/estimate-select";
import { isSummedEstimateType, useCanSumEstimates, useCanTrackSpend } from "@/components/estimates/create/helper";
import { getEstimateIcon } from "@/components/estimates/estimate-icon";
// hooks
import { useProjectEstimates } from "@/hooks/store/estimates";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
// services
import estimateService from "@/services/estimate.service";

const ROW_GRID = "grid items-center gap-1";

/** Spent time and cost: worked out from logged time, so shown as text and never typed in. */
function SpendValue({ value }: { value: string | undefined }) {
  const { t } = useTranslation();

  return (
    <div className="flex h-8 min-w-0 items-center px-2 text-body-xs-regular text-tertiary">
      <span className="truncate">{value ?? t("common.none")}</span>
    </div>
  );
}

/** A value taken from the sub-work items: shown, never picked. */
function SummedValue({ value, hint }: { value: string | undefined; hint: string }) {
  const { t } = useTranslation();

  return (
    <div className="flex h-8 min-w-0 items-center gap-1 px-2 text-body-xs-regular text-tertiary" title={hint}>
      <span aria-hidden>Σ</span>
      <span className="truncate">{value ?? t("common.none")}</span>
    </div>
  );
}

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  /** The work item's value in the primary estimate. */
  primaryValue: string | null | undefined;
  disabled: boolean;
  onPrimaryChange: (value: string | null) => void;
};

/** One property row per estimate the project uses. */
export const IssueEstimateRows = observer(function IssueEstimateRows(props: Props) {
  const { workspaceSlug, projectId, issueId, primaryValue, disabled, onPrimaryChange } = props;
  const { t } = useTranslation();
  const { activeEstimateIdsByProjectId, currentActiveEstimateIdByProjectId, estimateById } = useProjectEstimates();
  const estimateIds = activeEstimateIdsByProjectId(projectId);
  const primaryId = currentActiveEstimateIdByProjectId(projectId);
  const hasSeveral = estimateIds.length > 1;

  const canTrackSpend = useCanTrackSpend(workspaceSlug);
  const { data: spendValues, mutate: mutateSpend } = useSWR(
    canTrackSpend && estimateIds.length > 0 ? `ISSUE_SPEND_VALUES_${issueId}` : null,
    () => estimateService.fetchIssueSpendValues(workspaceSlug, projectId, issueId)
  );

  // a work item with sub-work items shows their sum instead of values of its own
  const {
    issue: { getIssueById },
    subIssues: { subIssuesByIssueId },
    fetchActivities,
  } = useIssueDetail();
  const canSum = useCanSumEstimates(workspaceSlug);
  const subCount = getIssueById(issueId)?.sub_issues_count ?? 0;
  // the sum is read again when a sub-work item listed here changes
  const subSignature = (subIssuesByIssueId(issueId) ?? []).map((id) => getIssueById(id)?.estimate_point).join();
  const { data: rollup } = useSWR(
    canSum && estimateIds.length > 0 ? `ISSUE_ESTIMATE_ROLLUP_${issueId}_${subCount}_${subSignature}` : null,
    () => estimateService.fetchIssueEstimateRollup(workspaceSlug, projectId, issueId),
    { keepPreviousData: false }
  );
  const hasSubItems = rollup ? rollup.has_sub_items : canSum && subCount > 0;

  const showError = () =>
    setToast({
      type: "error",
      title: t("error"),
      message: t("project_settings.estimates.validation.unable_to_process"),
    });

  const handleSpendChange = async (
    estimateId: string,
    payload: { estimate_point_id: string | null } | { amount: string }
  ) => {
    try {
      await estimateService.setIssueSpendValue(workspaceSlug, projectId, issueId, estimateId, payload);
    } catch {
      showError();
    }
    void fetchActivities(workspaceSlug, projectId, issueId, "mutate");
    await mutateSpend();
  };

  // logging or stopping time changes the spent time and cost of the work item
  useEffect(() => {
    const refresh = () => void mutateSpend();
    window.addEventListener("plane_timer_change", refresh);
    return () => window.removeEventListener("plane_timer_change", refresh);
  }, [mutateSpend]);

  // the primary id is part of the key: values move between the two places when it changes
  const { data: values, mutate } = useSWR(hasSeveral ? `ISSUE_ESTIMATE_VALUES_${issueId}_${primaryId}` : null, () =>
    estimateService.fetchIssueEstimateValues(workspaceSlug, projectId, issueId)
  );

  const handleChange = async (estimateId: string, pointId: string | null) => {
    try {
      await estimateService.setIssueEstimateValue(workspaceSlug, projectId, issueId, estimateId, pointId);
    } catch {
      showError();
    }
    void fetchActivities(workspaceSlug, projectId, issueId, "mutate");
    await mutate();
  };

  const columns = canTrackSpend ? "grid-cols-[6.5rem_minmax(0,1fr)_minmax(0,1fr)]" : "grid-cols-[6.5rem_minmax(0,1fr)]";

  return (
    <>
      {/* column header, on the same grid as the rows so it lines up with the values */}
      <div className={cn(ROW_GRID, columns, "text-caption-sm-medium text-placeholder")}>
        <span />
        <span className="px-2">{t("common.estimate")}</span>
        {canTrackSpend && <span className="px-2">{t("issue.spend")}</span>}
      </div>
      {estimateIds.map((estimateId) => {
        const estimate = estimateById(estimateId);
        const type = estimate?.type;
        const spend = spendValues?.find((row) => row.estimate_id === estimateId);
        const isPrimary = estimateId === primaryId;
        const label = hasSeveral && type ? t(`project_settings.estimates.systems.${type}.label`) : t("common.estimate");

        const EstimateIcon = getEstimateIcon(type);
        const isSummed = hasSubItems && isSummedEstimateType(type);
        const sums = rollup?.values.find((row) => row.estimate_id === estimateId);
        const sumText = (value: string | null | undefined) =>
          value == null ? undefined : formatEstimateValue(value, estimate);
        // cost worked out from logged time: shown as a hint, a typed value replaces it
        const auto = isSummed ? sums : spend;
        const autoAmount = isSummed ? sums?.spend : spend?.amount;
        const uncoveredHours = Math.round(((auto?.uncovered_seconds ?? 0) / 3600) * 100) / 100;

        return (
          <div key={estimateId} className={cn(ROW_GRID, columns, "min-h-8")}>
            <div className="flex min-w-0 items-center gap-1.5 text-body-xs-regular text-tertiary">
              <EstimateIcon className="size-4 shrink-0" />
              <span className="truncate" title={label}>
                {label}
              </span>
            </div>
            <div className="min-w-0">
              {isSummed ? (
                <SummedValue value={sumText(sums?.estimate)} hint={t("issue.estimate_rollup_hint")} />
              ) : (
                <EstimateSelect
                  estimateId={estimateId}
                  showTriggerIcon={false}
                  value={
                    isPrimary
                      ? (primaryValue ?? undefined)
                      : values?.find((row) => row.estimate_id === estimateId)?.estimate_point_id
                  }
                  onChange={(pointId: string | null) => {
                    if (isPrimary) onPrimaryChange(pointId);
                    else void handleChange(estimateId, pointId);
                  }}
                  projectId={projectId}
                  disabled={disabled}
                  variant="select-ghost-md"
                  className="h-8"
                  placeholder={t("common.none")}
                  tooltip={{ heading: label }}
                />
              )}
            </div>
            {canTrackSpend && (
              <div className="flex min-w-0 items-center">
                {isSummed ? (
                  <SummedValue value={sumText(sums?.spend)} hint={t("issue.estimate_rollup_hint")} />
                ) : type === EEstimateSystem.TIME || type === EEstimateSystem.COST ? (
                  <SpendValue
                    value={spend?.amount != null ? formatEstimateValue(String(spend.amount), estimate) : undefined}
                  />
                ) : (
                  <EstimateSelect
                    estimateId={estimateId}
                    showTriggerIcon={false}
                    value={spend?.estimate_point_id ?? undefined}
                    onChange={(pointId: string | null) =>
                      void handleSpendChange(estimateId, { estimate_point_id: pointId })
                    }
                    projectId={projectId}
                    disabled={disabled}
                    variant="select-ghost-md"
                    className="h-8"
                    placeholder={t("common.none")}
                    tooltip={{ heading: `${t("issue.spend")} ${label}` }}
                  />
                )}
              </div>
            )}
            {canTrackSpend && auto?.is_auto && (
              <div className="col-span-full flex flex-col text-caption-sm-regular text-placeholder">
                {autoAmount != null && (
                  <span>{t("issue.spend_auto", { amount: formatEstimateValue(String(autoAmount), estimate) })}</span>
                )}
                {uncoveredHours > 0 && (
                  <span className="text-warning-primary">{t("issue.spend_uncovered", { hours: uncoveredHours })}</span>
                )}
              </div>
            )}
          </div>
        );
      })}
      {hasSubItems && estimateIds.some((id) => isSummedEstimateType(estimateById(id)?.type)) && (
        <p className="text-caption-sm-regular text-placeholder">Σ {t("issue.estimate_rollup_hint")}</p>
      )}
    </>
  );
});
