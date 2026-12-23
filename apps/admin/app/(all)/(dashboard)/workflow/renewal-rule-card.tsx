/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { Input } from "@makeplane/propel/components/input";
import { Switch } from "@makeplane/propel/components/switch";
import type { TWorkflowRenewalChannel, TWorkflowRenewalRule } from "@plane/types";
import { parseDays } from "@/lib/workflow-rule-form";

import { BillingEmptyState, BillingSection } from "../billing/components/billing-layout";
import { useBillingFormat } from "../billing/use-billing-format";
import { getErrorMessage } from "../billing/utils";
import { Check, toggled, WORKFLOW_RENEWAL_KEY, workflowRuleService } from "./shared";

const RENEWAL_CHANNELS: TWorkflowRenewalChannel[] = ["in_app", "sms", "bale", "email"];

/** The renewal reminder the billing service already sends, shown as one more ready rule. */
export function RenewalRuleCard() {
  const { t, language, formatNumber } = useBillingFormat();
  const { data, error, mutate } = useSWR(WORKFLOW_RENEWAL_KEY, () => workflowRuleService.renewalRule());
  const [message, setMessage] = useState<string | null>(null);

  const save = async (change: Partial<TWorkflowRenewalRule>) => {
    setMessage(null);
    try {
      await workflowRuleService.updateRenewalRule(change);
      await mutate();
      setMessage(t("rules.saved"));
    } catch (err) {
      setMessage(getErrorMessage(err, t("rules.save_failed")));
    }
  };

  const written = (days: number[]) => days.map((day) => formatNumber(day)).join(language === "fa" ? "، " : ", ");

  return (
    <BillingSection title={t("rules.renewal.title")}>
      {error ? (
        <BillingEmptyState message={getErrorMessage(error, t("rules.renewal.load_failed"))} />
      ) : !data ? (
        <BillingEmptyState message={t("rules.loading")} />
      ) : (
        <>
          <div className="flex items-start justify-between gap-4">
            <div className="flex flex-col gap-1">
              <span className="text-body-xs-regular text-secondary">{t("rules.renewal.description")}</span>
              <span className="text-body-xs-regular text-tertiary">{t("rules.renewal.off_hint")}</span>
            </div>
            <Switch
              size="sm"
              checked={data.is_enabled}
              onCheckedChange={(checked) => save({ is_enabled: checked })}
              aria-label={t("rules.renewal.switch")}
            />
          </div>
          <label className="flex max-w-xs flex-col gap-1">
            <span className="text-13 text-tertiary">{t("rules.renewal.days")}</span>
            <Input
              size="lg"
              key={data.days_before.join()}
              defaultValue={written(data.days_before)}
              onBlur={(event) => {
                const days = parseDays(event.target.value);
                if (!days) return setMessage(t("rules.renewal.days_invalid"));
                if (days.join() !== data.days_before.join()) save({ days_before: days });
              }}
            />
          </label>
          <div className="flex flex-col gap-2">
            <span className="text-13 text-tertiary">{t("rules.form.channels")}</span>
            <div className="flex flex-wrap gap-4">
              {RENEWAL_CHANNELS.map((channel) => (
                <Check
                  key={channel}
                  label={t(`rules.channel.${channel}`)}
                  checked={data.channels.includes(channel)}
                  // the last channel stays: switching the reminder off is what the switch is for
                  disabled={data.channels.length === 1 && data.channels[0] === channel}
                  onChange={(on) => save({ channels: toggled(RENEWAL_CHANNELS, data.channels, channel, on) })}
                />
              ))}
            </div>
          </div>
        </>
      )}
      {message && <p className="text-body-xs-regular text-secondary">{message}</p>}
    </BillingSection>
  );
}
