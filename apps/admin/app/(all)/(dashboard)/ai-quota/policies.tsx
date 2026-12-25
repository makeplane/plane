/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import type { TAICongestionPolicy, TAIQuotaSettings, TAISalesPolicy } from "@plane/types";

import { useAdminLanguage } from "@/hooks/use-admin-language";
import { getErrorMessage } from "../billing/utils";
import { LabeledSelect } from "./select";

const SALES: TAISalesPolicy[] = ["strict", "factor", "usage", "open", "stopped"];
const CONGESTION: TAICongestionPolicy[] = ["fair", "priority", "reject"];
const NUMBERS = ["sales_factor", "usage_percent", "usage_days", "alert_percent", "workspace_concurrency"] as const;

type TProps = { settings: TAIQuotaSettings; onSave: (data: Partial<TAIQuotaSettings>) => Promise<unknown> };

export function Policies({ settings, onSave }: TProps) {
  const { t } = useAdminLanguage();
  const [draft, setDraft] = useState<Partial<TAIQuotaSettings>>({});
  const [numbers, setNumbers] = useState<Partial<Record<(typeof NUMBERS)[number], string>>>({});
  const [message, setMessage] = useState<string | null>(null);
  const value = { ...settings, ...draft };
  const changed = Object.keys(draft).length + Object.keys(numbers).length > 0;

  const save = async () => {
    setMessage(null);
    const data: Partial<TAIQuotaSettings> = { ...draft };
    for (const key of NUMBERS) {
      const typed = numbers[key];
      if (typed !== undefined && typed.trim() !== "") data[key] = Number(typed);
    }
    try {
      await onSave(data);
      setDraft({});
      setNumbers({});
    } catch (error) {
      setMessage(getErrorMessage(error, t("ai_workers.save_failed")));
    }
  };

  const sales = SALES.map((policy) => ({
    value: policy,
    label: t(policy === "factor" ? "ai_quota.sales_factor_option" : `ai_quota.sales_${policy}`),
  }));

  return (
    <div className="flex flex-col gap-3">
      <div className="grid gap-3 md:grid-cols-3">
        <LabeledSelect
          label={t("ai_quota.plan_policy")}
          value={value.plan_policy}
          options={sales}
          onChange={(plan_policy) => setDraft((d) => ({ ...d, plan_policy }))}
        />
        <LabeledSelect
          label={t("ai_quota.pack_policy")}
          value={value.pack_policy}
          options={sales}
          onChange={(pack_policy) => setDraft((d) => ({ ...d, pack_policy }))}
        />
        <LabeledSelect
          label={t("ai_quota.congestion_policy")}
          value={value.congestion_policy}
          options={CONGESTION.map((policy) => ({ value: policy, label: t(`ai_quota.congestion_${policy}`) }))}
          onChange={(congestion_policy) => setDraft((d) => ({ ...d, congestion_policy }))}
        />
        {NUMBERS.map((key) => (
          <label key={key} className="flex flex-col gap-1">
            <span className="text-body-xs-regular text-tertiary">{t(`ai_quota.${key}`)}</span>
            <Input
              size="md"
              type="number"
              value={numbers[key] ?? String(settings[key])}
              onChange={(event) => setNumbers((current) => ({ ...current, [key]: event.target.value }))}
            />
          </label>
        ))}
      </div>
      <div>
        <Button
          variant="secondary"
          stretch="auto"
          size="md"
          label={t("common.save_changes")}
          disabled={!changed}
          onClick={save}
        />
      </div>
      {message && <p className="text-body-xs-regular text-secondary">{message}</p>}
    </div>
  );
}
