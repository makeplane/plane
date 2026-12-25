/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import useSWR from "swr";
// plane imports
import { Select } from "@plane/blocks/select";
import { useTranslation } from "@plane/i18n";
// components
import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
import { FEATURE_NOT_IN_PLAN_CODE } from "@/components/teams/team-errors";
// local imports
import { EstimateAccuracyService } from "./service";
import type { TAccuracyAttribute } from "./service";
import { EstimateAccuracyView } from "./view";

/** Catalogue code of the flag (registered by billing migration 0031). */
const ESTIMATE_ACCURACY_FLAG_CODE = "estimate_accuracy";
/** Without spend there is nothing to compare the estimates with. */
const ESTIMATE_SPEND_FLAG_CODE = "estimate_spend";

const accuracyService = new EstimateAccuracyService();

type TEstimateAccuracySectionProps = {
  workspaceSlug: string;
  projectId: string;
};

export const EstimateAccuracySection = ({ workspaceSlug, projectId }: TEstimateAccuracySectionProps) => {
  const { t } = useTranslation();
  const { allowed: isAccuracyAllowed } = useWorkspaceFeatureAccess(workspaceSlug, ESTIMATE_ACCURACY_FLAG_CODE);
  const { allowed: isSpendAllowed } = useWorkspaceFeatureAccess(workspaceSlug, ESTIMATE_SPEND_FLAG_CODE);
  const isAllowed = isAccuracyAllowed === true && isSpendAllowed === true;
  // undefined asks for the primary attribute
  const [estimateId, setEstimateId] = useState<string | undefined>(undefined);

  const { data, error, isLoading, mutate } = useSWR(
    isAllowed ? ["estimateAccuracy", workspaceSlug, projectId, estimateId] : null,
    () => accuracyService.retrieve(workspaceSlug, projectId, estimateId),
    {
      // keeps the picker on screen while another attribute loads; its figures are hidden below
      keepPreviousData: true,
      shouldRetryOnError: (failure: { code?: string }) => failure.code !== FEATURE_NOT_IN_PLAN_CODE,
    }
  );

  if (!isAllowed || (error as { code?: string } | undefined)?.code === FEATURE_NOT_IN_PLAN_CODE) return null;
  if (!data && !error) return null;
  if (data && data.attributes.length === 0) return null;

  // the figures on hand may belong to the attribute picked before
  const isStale = !data || (estimateId !== undefined && data.selected_attribute_id !== estimateId);
  const attributes: TAccuracyAttribute[] = data?.attributes ?? [];
  const selected = attributes.find((attribute) => attribute.id === (estimateId ?? data?.selected_attribute_id)) ?? null;

  return (
    <section className="flex flex-col gap-4 rounded-lg border border-subtle bg-surface-1 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-body-sm-semibold text-primary">{t("project_dashboard.accuracy.title")}</h2>
        {attributes.length > 0 && (
          <div className="flex shrink-0 items-center gap-2">
            <span className="text-body-xs-regular text-tertiary">{t("home.project_report.attribute")}</span>
            <Select<TAccuracyAttribute>
              getValues={() => attributes}
              value={selected}
              onChange={(value) => setEstimateId(value ? String(value) : undefined)}
              getOptionValue={(option) => option.id}
              getOptionLabel={(option) => option.name}
              showSearch={false}
              pinSelected={false}
            >
              <Select.Trigger variant="select-md" className="w-auto">
                <span>{selected?.name ?? ""}</span>
              </Select.Trigger>
            </Select>
          </div>
        )}
      </div>

      {!isStale && data ? (
        <EstimateAccuracyView workspaceSlug={workspaceSlug} projectId={projectId} data={data} />
      ) : error ? (
        <div className="flex flex-col items-start gap-3">
          <div className="text-body-sm-regular text-secondary">{t("project_dashboard.accuracy.error")}</div>
          <Button
            variant="secondary"
            size="sm"
            stretch="auto"
            label={t("project_dashboard.retry")}
            disabled={isLoading}
            onClick={() => void mutate()}
          />
        </div>
      ) : (
        <div role="status" className="text-body-xs-regular text-tertiary">
          {t("common.loading")}
        </div>
      )}
    </section>
  );
};
