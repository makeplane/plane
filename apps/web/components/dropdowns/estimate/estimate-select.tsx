/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useMemo } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import type { EstimateOption } from "@plane/blocks/property-select";
import { EstimateSelect as EstimateSelectBlock } from "@plane/blocks/property-select";
import type { SelectTooltip, SelectTooltipOverride, SelectVariant } from "@plane/blocks/select";
import { useTranslation } from "@plane/i18n";
import { formatEstimateValue } from "@plane/utils";
import { isSummedEstimateType, useCanSumEstimates } from "@/components/estimates/create/helper";
import { getEstimateIcon } from "@/components/estimates/estimate-icon";
// hooks
import { useProjectEstimates } from "@/hooks/store/estimates";
import { useEstimate } from "@/hooks/store/estimates/use-estimate";
// store
import type { IEstimate } from "@/store/estimates/estimate";
import { useProjectManagerAccess } from "@/components/project/use-project-manager-access";
import { useProjectCapabilities } from "@/hooks/use-effective-capabilities";

type Props = {
  value: string | undefined | null;
  /** Receives `null` when "No estimate" is picked, so the PATCH payload clears the field server-side. */
  onChange: (val: string | null) => void;
  projectId: string | undefined;
  /** Which of the project's estimates to pick from. Defaults to the primary one. */
  estimateId?: string;
  /** Sub-work items of the item being edited; with any, a summed estimate cannot be picked here. */
  subWorkItemCount?: number;
  /** Shows the system's icon beside the value. Defaults to `true`. */
  showTriggerIcon?: boolean;
  variant: SelectVariant;
  disabled?: boolean;
  placeholder?: string;
  onClose?: () => void;
  className?: string;
  tooltip?: SelectTooltip;
  /** Tab order of the trigger, for forms that sequence focus explicitly (`ETabIndices`). */
  tabIndex?: number;
};

/** Formats a raw estimate point value for display, according to the estimate system. */
function formatEstimatePointValue(estimate: IEstimate | undefined, rawValue: string): string {
  return formatEstimateValue(rawValue, estimate);
}

/** Display value of one of an estimate's points, or `undefined` when the point isn't loaded. */
export function getEstimatePointDisplayValue(estimate: IEstimate | undefined, pointId: string): string | undefined {
  // CE's `useEstimate` returns an empty object while no estimate is active, so the lookup is optional-called.
  const point = estimate?.estimatePointById?.(pointId);
  return point ? formatEstimatePointValue(estimate, point.value ?? "") : undefined;
}

/** Maps an estimate's points to dropdown options, optionally filtered by a case-insensitive search term. */
function toEstimateOptions(estimate: IEstimate | undefined, search: string | undefined): EstimateOption[] {
  const points = estimate?.estimatePointIds ?? [];
  return points.flatMap((id) => {
    const point = estimate?.estimatePointById(id);
    if (!point) return [];
    const displayValue = formatEstimatePointValue(estimate, point.value ?? "");
    if (search && !displayValue.toLowerCase().includes(search.toLowerCase())) return [];
    return [{ id, displayValue }];
  });
}

export const EstimateSelect = observer(function EstimateSelect(props: Props) {
  const {
    value,
    onChange,
    projectId,
    estimateId,
    subWorkItemCount,
    showTriggerIcon,
    variant,
    disabled,
    placeholder,
    onClose,
    className,
    tooltip,
    tabIndex,
  } = props;
  // i18n
  const { t } = useTranslation();
  const resolvedTooltip = useMemo<SelectTooltipOverride | undefined>(() => {
    if (!tooltip) return undefined;
    const override = typeof tooltip === "object" ? tooltip : undefined;
    return {
      heading: override?.heading ?? t("project_settings.estimates.label"),
      emptyContent: override?.emptyContent ?? t("common.none"),
    };
  }, [tooltip, t]);
  // router
  const { workspaceSlug } = useParams();
  // store hooks
  const { currentActiveEstimateIdByProjectId, areEstimateEnabledByProjectId, getProjectEstimates, getEstimateById } =
    useProjectEstimates();

  const { canManage } = useProjectManagerAccess(workspaceSlug?.toString(), projectId);
  const { hasCapability } = useProjectCapabilities(workspaceSlug?.toString(), projectId);
  const canEstimate = hasCapability("work_item.cancel_estimate", canManage);
  const currentActiveEstimateId = estimateId ?? (projectId ? currentActiveEstimateIdByProjectId(projectId) : undefined);
  const estimate = useEstimate(currentActiveEstimateId);
  const canSum = useCanSumEstimates(workspaceSlug?.toString());
  const isSummed =
    !!subWorkItemCount &&
    canSum &&
    isSummedEstimateType(currentActiveEstimateId ? getEstimateById(currentActiveEstimateId)?.type : undefined);

  // Resolves the project's active estimate, fetching it first if it isn't loaded yet.
  const resolveActiveEstimate = useCallback(async (): Promise<IEstimate | undefined> => {
    if (!projectId) return undefined;

    let activeEstimateId = estimateId ?? currentActiveEstimateIdByProjectId(projectId);
    if (!activeEstimateId && workspaceSlug) {
      await getProjectEstimates(workspaceSlug.toString(), projectId);
      activeEstimateId = estimateId ?? currentActiveEstimateIdByProjectId(projectId);
    }
    return activeEstimateId ? getEstimateById(activeEstimateId) : undefined;
  }, [projectId, estimateId, workspaceSlug, currentActiveEstimateIdByProjectId, getProjectEstimates, getEstimateById]);

  // Fetches lazily, once per open (`Select`'s infinite mode) — not on mount. A row nobody clicks
  // never fires a request; a project with estimates disabled never fires one either.
  const getValues = useCallback(
    async ({ search }: { search?: string }) => {
      if (!projectId || !areEstimateEnabledByProjectId(projectId)) return { results: [] };

      const activeEstimate = await resolveActiveEstimate();
      return { results: toEstimateOptions(activeEstimate, search) };
    },
    [projectId, areEstimateEnabledByProjectId, resolveActiveEstimate]
  );

  // the item's own value no longer counts, so none is shown
  const displayValue = value && !isSummed ? getEstimatePointDisplayValue(estimate, value) : undefined;
  const selected: EstimateOption | null = value && displayValue !== undefined ? { id: value, displayValue } : null;

  return (
    <EstimateSelectBlock
      icon={getEstimateIcon(estimate?.type)}
      showTriggerIcon={showTriggerIcon}
      getValues={getValues}
      value={selected}
      // CE change: a clear emits `null`, not `undefined` — JSON serialization drops `undefined` keys,
      // so the server would otherwise keep the old estimate.
      onChange={(id) => onChange(id || null)}
      variant={variant}
      disabled={disabled || isSummed || !canEstimate}
      placeholder={isSummed ? "Σ" : placeholder}
      onClose={onClose}
      className={className}
      clearLabel={t("project_settings.estimates.no_estimate")}
      tooltip={isSummed ? { heading: t("issue.estimate_rollup_hint") } : resolvedTooltip}
      tabIndex={tabIndex}
    />
  );
});
