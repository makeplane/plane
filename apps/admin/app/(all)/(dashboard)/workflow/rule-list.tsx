/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import { Switch } from "@makeplane/propel/components/switch";
import type { TWorkflowRule } from "@plane/types";

import { useBillingFormat } from "../billing/use-billing-format";
import { getErrorMessage } from "../billing/utils";
import { describeActions, describeTrigger, workflowRuleService } from "./shared";

type TProps = {
  rules: TWorkflowRule[];
  onChanged: () => Promise<unknown>;
  onEdit: (rule: TWorkflowRule) => void;
  onHistory: (rule: TWorkflowRule) => void;
};

export function RuleList({ rules, onChanged, onEdit, onHistory }: TProps) {
  const format = useBillingFormat();
  const { t } = format;
  const [busyId, setBusyId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const run = async (rule: TWorkflowRule, action: () => Promise<unknown>) => {
    setBusyId(rule.id);
    setMessage(null);
    try {
      await action();
      await onChanged();
      setMessage(t("rules.saved"));
    } catch (err) {
      setMessage(getErrorMessage(err, t("rules.save_failed")));
    } finally {
      setBusyId(null);
      setDeletingId(null);
    }
  };

  return (
    <div className="flex flex-col divide-y divide-subtle">
      {rules.map((rule) => (
        <div key={rule.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
          <div className="flex min-w-64 flex-1 flex-col gap-1">
            <div className="flex items-center gap-2">
              <span className="text-body-sm-medium text-primary">{rule.name}</span>
              {rule.code && <Badge size="xs" variant="info" label={t("rules.ready")} />}
            </div>
            <span className="text-body-xs-regular text-tertiary">{describeTrigger(rule, format)}</span>
            <span className="text-body-xs-regular text-tertiary">{describeActions(rule, format)}</span>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              stretch="auto"
              size="sm"
              label={t("rules.history")}
              onClick={() => onHistory(rule)}
            />
            <Button variant="secondary" stretch="auto" size="sm" label={t("rules.edit")} onClick={() => onEdit(rule)} />
            {!rule.code && (
              <Button
                variant="danger-outline"
                stretch="auto"
                size="sm"
                label={deletingId === rule.id ? t("rules.delete_confirm") : t("rules.delete")}
                onClick={() =>
                  deletingId === rule.id ? run(rule, () => workflowRuleService.remove(rule.id)) : setDeletingId(rule.id)
                }
              />
            )}
            <Switch
              size="sm"
              checked={rule.is_enabled}
              disabled={busyId === rule.id}
              onCheckedChange={(checked) =>
                run(rule, () => workflowRuleService.update(rule.id, { is_enabled: checked }))
              }
              aria-label={t("rules.switch", { name: rule.name })}
            />
          </div>
        </div>
      ))}
      {message && <p className="py-2 text-body-xs-regular text-secondary">{message}</p>}
    </div>
  );
}
