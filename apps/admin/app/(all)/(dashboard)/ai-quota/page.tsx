/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Link } from "react-router";
import useSWR from "swr";
import { Input } from "@makeplane/propel/components/input";
import type { TAIQuotaSettings, TAIQuotaWindow } from "@plane/types";

import { BillingEmptyState, BillingRTLFrame, BillingSection } from "../billing/components/billing-layout";
import { useBillingFormat } from "../billing/use-billing-format";
import { getErrorMessage } from "../billing/utils";
import { FiguresForm } from "./figures-form";
import { Packs } from "./packs";
import { Policies } from "./policies";
import { AI_QUOTA_KEY, AI_WINDOWS, aiQuotaService } from "./shared";
import { WorkspaceRow } from "./workspace-row";

const pick = (settings: TAIQuotaSettings, prefix: "capacity" | "default") =>
  Object.fromEntries(AI_WINDOWS.map((w) => [w, settings[`${prefix}_${w}`]])) as Record<TAIQuotaWindow, number | null>;

export default function AIQuotaPage() {
  const { t, formatNumber } = useBillingFormat();
  const [search, setSearch] = useState("");
  const { data, error, isLoading, mutate } = useSWR([AI_QUOTA_KEY, search], () => aiQuotaService.overview(search), {
    refreshInterval: 30_000,
    keepPreviousData: true,
  });

  const save = (prefix: "capacity" | "default") => async (values: Record<TAIQuotaWindow, number | null>) => {
    // a default share cannot be empty; an empty capacity means none is set
    const entries = AI_WINDOWS.filter((w) => prefix === "capacity" || values[w] !== null).map((w) => [
      `${prefix}_${w}`,
      values[w],
    ]);
    await aiQuotaService.updateSettings(Object.fromEntries(entries) as Partial<TAIQuotaSettings>);
    await mutate();
  };

  return (
    <BillingRTLFrame title={t("menu.ai_quota")} description={t("menu.ai_quota_hint")}>
      <div>
        <Link to="/help/?topic=ai-quota" className="text-body-xs-medium text-accent-primary">
          {t("ai_workers.guide")}
        </Link>
      </div>
      {error ? (
        <BillingEmptyState message={getErrorMessage(error, t("ai_quota.load_failed"))} />
      ) : isLoading || !data ? (
        <BillingEmptyState message={t("ai_workers.loading")} />
      ) : (
        <>
          <BillingSection title={t("ai_quota.capacity")}>
            {AI_WINDOWS.some((w) => data.settings[`capacity_${w}`] === null) && (
              <p className="text-body-xs-medium text-accent-primary">{t("ai_quota.no_capacity")}</p>
            )}
            <p className="text-body-xs-regular text-secondary">
              {AI_WINDOWS.map(
                (w) => `${t(`ai_quota.window_${w}`)}: ${formatNumber(data.usage[w].used)} ${t("ai_quota.tokens")}`
              ).join(" · ")}
            </p>
            <FiguresForm
              values={pick(data.settings, "capacity")}
              placeholder={t("ai_quota.not_set")}
              onSave={save("capacity")}
            />
          </BillingSection>

          <BillingSection title={t("ai_quota.defaults")}>
            <p className="text-body-xs-regular text-secondary">{t("ai_quota.defaults_hint")}</p>
            <FiguresForm values={pick(data.settings, "default")} onSave={save("default")} />
          </BillingSection>

          <BillingSection title={t("ai_quota.selling")}>
            <p className="text-body-xs-regular text-secondary">
              {t("ai_quota.sold", {
                daily: formatNumber(data.sold.daily),
                weekly: formatNumber(data.sold.weekly),
                peak: formatNumber(data.peak.daily),
              })}
            </p>
            {data.alerts.length > 0 && (
              <p className="text-body-xs-medium text-accent-primary">
                {t("ai_quota.alert", { windows: data.alerts.map((w) => t(`ai_quota.window_${w}`)).join("، ") })}
              </p>
            )}
            <Policies
              settings={data.settings}
              onSave={async (values) => {
                await aiQuotaService.updateSettings(values);
                await mutate();
              }}
            />
          </BillingSection>

          <Packs />

          <BillingSection title={t("ai_quota.models")}>
            {data.models.length === 0 ? (
              <BillingEmptyState message={t("ai_quota.nothing_used")} />
            ) : (
              data.models.map((model) => (
                <p key={model.model_id} className="text-body-xs-regular text-secondary">
                  <span dir="ltr" className="text-body-xs-medium text-primary">
                    {model.model_id}
                  </span>{" "}
                  {AI_WINDOWS.map((w) => `${t(`ai_quota.window_${w}`)}: ${formatNumber(model.used[w])}`).join(" · ")}
                </p>
              ))
            )}
          </BillingSection>

          <BillingSection title={t("ai_quota.workspaces")}>
            <div className="max-w-sm">
              <Input
                size="md"
                placeholder={t("ai_quota.search")}
                aria-label={t("ai_quota.search")}
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </div>
            <div className="flex flex-col divide-y divide-subtle">
              {data.workspaces.length === 0 ? (
                <BillingEmptyState message={t("ai_quota.nothing_used")} />
              ) : (
                data.workspaces.map((workspace) => (
                  <WorkspaceRow key={workspace.id} workspace={workspace} onChanged={() => mutate()} />
                ))
              )}
            </div>
          </BillingSection>
        </>
      )}
    </BillingRTLFrame>
  );
}
