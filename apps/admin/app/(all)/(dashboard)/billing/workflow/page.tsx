/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { BillingService, BILLING_WORKFLOW_SETTINGS } from "@plane/services";
import type { TWorkflowSettingDefault } from "@plane/types";
import { Switch } from "@makeplane/propel/components/switch";
import type { TAdminMessageKey } from "@/i18n/admin-messages";

import { BillingEmptyState, BillingNav, BillingRTLFrame, BillingSection } from "../components/billing-layout";
import { useBillingFormat } from "../use-billing-format";
import { getErrorMessage } from "../utils";

const AUTO_CLOSE_MAX_MONTHS = 12;

const SOURCE_LABEL_KEYS: Record<TWorkflowSettingDefault["source"], TAdminMessageKey> = {
  instance: "workflow.source.instance",
  default: "workflow.source.default",
};

export default function BillingWorkflowPage() {
  const { t } = useBillingFormat();
  const { data, error, isLoading, mutate } = useSWR(BILLING_WORKFLOW_SETTINGS, () =>
    BillingService.workflowSettingDefaults()
  );
  const [message, setMessage] = useState<string | null>(null);

  const items: TWorkflowSettingDefault[] = data ?? [];

  const save = async (key: TWorkflowSettingDefault["key"], value: unknown) => {
    setMessage(null);
    try {
      await BillingService.updateWorkflowSettingDefault(key, value);
      await mutate();
      setMessage(t("workflow.saved"));
    } catch (err) {
      setMessage(getErrorMessage(err, t("workflow.save_failed")));
    }
  };

  return (
    <BillingRTLFrame title={t("workflow.title")} description={t("workflow.description")}>
      <BillingNav />
      {error ? (
        <BillingEmptyState message={getErrorMessage(error, t("workflow.load_failed"))} />
      ) : isLoading ? (
        <BillingEmptyState message={t("workflow.loading")} />
      ) : (
        <BillingSection title={t("workflow.section")}>
          <div className="flex flex-col divide-y divide-subtle">
            {items.map((item) => {
              if (item.key === "state_rollup") {
                const enabled = (item.value as { enabled: boolean }).enabled;
                return (
                  <div key={item.key} className="flex items-start justify-between gap-4 py-3">
                    <div className="flex flex-col gap-1">
                      <span className="text-body-sm-medium text-primary">{t("workflow.rollup.label")}</span>
                      <span className="text-body-xs-regular text-tertiary">{t(SOURCE_LABEL_KEYS[item.source])}</span>
                    </div>
                    <Switch
                      size="sm"
                      checked={enabled}
                      onCheckedChange={(checked) => save("state_rollup", { enabled: checked })}
                      aria-label={t("workflow.rollup.label")}
                    />
                  </div>
                );
              }

              if (item.key === "auto_close") {
                return (
                  <div key={item.key} className="flex items-start justify-between gap-4 py-3">
                    <div className="flex flex-col gap-1">
                      <span className="text-body-sm-medium text-primary">{t("workflow.auto_close.label")}</span>
                      <span className="text-body-xs-regular text-tertiary">{t("workflow.auto_close.hint")}</span>
                      <span className="text-body-xs-regular text-tertiary">{t(SOURCE_LABEL_KEYS[item.source])}</span>
                    </div>
                    <input
                      type="number"
                      aria-label={t("workflow.auto_close.label")}
                      min={0}
                      max={AUTO_CLOSE_MAX_MONTHS}
                      defaultValue={item.value as number}
                      className="w-20 rounded-md border border-subtle px-2 py-1 text-right"
                      onBlur={(event) => {
                        const months = Number(event.target.value);
                        if (!Number.isInteger(months) || months < 0 || months > AUTO_CLOSE_MAX_MONTHS) {
                          event.target.value = String(item.value);
                          setMessage(t("workflow.auto_close.range", { max: AUTO_CLOSE_MAX_MONTHS }));
                          return;
                        }
                        if (months !== item.value) save("auto_close", months);
                      }}
                    />
                  </div>
                );
              }

              return (
                <div key={item.key} className="flex items-start justify-between gap-4 py-3">
                  <div className="flex flex-col gap-1">
                    <span className="text-body-sm-medium text-primary">{t("workflow.blocked.label")}</span>
                    <span className="text-body-xs-regular text-tertiary">{t("workflow.blocked.hint")}</span>
                  </div>
                  <span className="text-body-xs-medium text-secondary">{t("workflow.always_on")}</span>
                </div>
              );
            })}
          </div>
          {message && <p className="text-body-xs-regular text-secondary">{message}</p>}
        </BillingSection>
      )}
    </BillingRTLFrame>
  );
}
