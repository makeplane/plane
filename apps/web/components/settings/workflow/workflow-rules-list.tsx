/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { useTranslation } from "@plane/i18n";
import type { TWorkspaceWorkflowRule } from "@plane/types";
// services
import { WorkflowRulesService } from "@/services/workflow-rules.service";

const workflowRulesService = new WorkflowRulesService();

type Props = {
  workspaceSlug: string;
};

/** The automation rules of the instance, each of which this workspace can switch off. */
export function WorkflowRulesList({ workspaceSlug }: Props) {
  const { t } = useTranslation();
  const [rules, setRules] = useState<TWorkspaceWorkflowRule[] | null>(null);
  const [notice, setNotice] = useState<"not_in_plan" | "load_error" | "save_error" | null>(null);

  useEffect(() => {
    setRules(null);
    setNotice(null);
    workflowRulesService
      .list(workspaceSlug)
      .then(setRules)
      .catch((error) => setNotice(error?.code === "feature_not_in_plan" ? "not_in_plan" : "load_error"));
  }, [workspaceSlug]);

  const toggle = async (ruleId: string, isOn: boolean) => {
    setNotice(null);
    try {
      const updated = await workflowRulesService.set(workspaceSlug, ruleId, isOn);
      setRules((current) => current?.map((rule) => (rule.id === ruleId ? updated : rule)) ?? null);
    } catch {
      setNotice("save_error");
    }
  };

  return (
    <section className="flex flex-col gap-3 border-t border-subtle pt-6">
      <div className="flex flex-col gap-1">
        <h4 className="text-body-sm-semibold text-primary">
          {t("workspace_settings.settings.workflow.rules_heading")}
        </h4>
        <p className="text-body-xs-regular text-tertiary">
          {t("workspace_settings.settings.workflow.rules_description")}
        </p>
      </div>
      {notice === "not_in_plan" && (
        <p className="text-body-sm-regular text-secondary">
          {t("workspace_settings.settings.workflow.rules_not_in_plan")}
        </p>
      )}
      {notice === "load_error" && (
        <p className="text-body-xs-regular text-danger-primary">
          {t("workspace_settings.settings.workflow.rules_load_error")}
        </p>
      )}
      {rules?.length === 0 && (
        <p className="text-body-sm-regular text-secondary">{t("workspace_settings.settings.workflow.rules_empty")}</p>
      )}
      <div className="flex flex-col divide-y divide-subtle">
        {rules?.map((rule) => (
          <div key={rule.id} className="flex items-center justify-between gap-4 py-3">
            <label className="text-body-sm-medium text-primary" htmlFor={`workflow-rule-${rule.id}`}>
              {rule.name}
            </label>
            <input
              id={`workflow-rule-${rule.id}`}
              type="checkbox"
              checked={rule.is_on}
              onChange={(event) => toggle(rule.id, event.target.checked)}
            />
          </div>
        ))}
      </div>
      {notice === "save_error" && (
        <p className="text-body-xs-regular text-danger-primary">
          {t("workspace_settings.settings.workflow.save_error")}
        </p>
      )}
    </section>
  );
}
