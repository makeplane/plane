/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TWorkflowRule } from "@plane/types";
import { WorkflowRuleService } from "@plane/services";
import type { TAdminMessageKey } from "@/i18n/admin-messages";
import type { useBillingFormat } from "../billing/use-billing-format";

export const workflowRuleService = new WorkflowRuleService();
export const WORKFLOW_RULES_KEY = "workflow-rules";
export const WORKFLOW_RUNS_KEY = "workflow-runs";
export const WORKFLOW_RENEWAL_KEY = "workflow-renewal-rule";

type TFormat = ReturnType<typeof useBillingFormat>;

/** The trigger of a rule in one line. */
export function describeTrigger(rule: TWorkflowRule, { t, formatNumber }: TFormat): string {
  const { from_hours: from, to_hours: to, state_group: group } = rule.trigger_config;
  if (rule.trigger === "work_item.state_changed")
    return t("rules.summary.state", { group: t(`rules.state.${group}` as TAdminMessageKey) });
  return to
    ? t("rules.summary.overdue_range", { from: formatNumber(from), to: formatNumber(to) })
    : t("rules.summary.overdue", { from: formatNumber(from) });
}

/** What a rule does, in one line. */
export function describeActions(rule: TWorkflowRule, { t }: TFormat): string {
  return rule.actions
    .map((action) => {
      if (action.type === "complete_duplicate") return t("rules.form.complete_duplicate");
      const who = action.config.recipients.map((item) => t(`rules.recipient.${item}`)).join("، ");
      const how = action.config.channels.map((item) => t(`rules.channel.${item}`)).join("، ");
      return `${t("rules.form.notify")}: ${who} (${how})`;
    })
    .join(" + ");
}

type TCheckProps = { checked: boolean; disabled?: boolean; label: string; onChange: (checked: boolean) => void };

export function Check({ checked, disabled, label, onChange }: TCheckProps) {
  return (
    <label className="flex items-center gap-2 text-body-xs-regular text-primary">
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  );
}

/** The list with the value added or taken out, kept in the order of \`all\`. */
export function toggled<T>(all: T[], current: T[], value: T, on: boolean): T[] {
  return all.filter((item) => (item === value ? on : current.includes(item)));
}
