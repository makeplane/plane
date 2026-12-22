/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
// services
import type {
  TWorkflowSettingItem,
  TWorkflowSettingKey,
  TWorkflowSettingSource,
} from "@/services/workflow-settings.service";
import { WorkflowSettingsService } from "@/services/workflow-settings.service";

const AUTO_CLOSE_MAX_MONTHS = 12;

const workflowSettingsService = new WorkflowSettingsService();

type Props = {
  workspaceSlug: string;
};

export const WorkflowSettingsList = observer(function WorkflowSettingsList(props: Props) {
  const { workspaceSlug } = props;
  // translation
  const { t } = useTranslation();
  // states
  const [items, setItems] = useState<TWorkflowSettingItem[]>([]);
  const [notInPlan, setNotInPlan] = useState(false);
  const [status, setStatus] = useState<"idle" | "saved" | "error">("idle");

  useEffect(() => {
    workflowSettingsService
      .list(workspaceSlug)
      .then(setItems)
      .catch((error) => {
        if (error?.code === "feature_not_in_plan") setNotInPlan(true);
      });
  }, [workspaceSlug]);

  const sourceLabel = (source: TWorkflowSettingSource) => {
    if (source === "workspace") return t("workspace_settings.settings.workflow.source_workspace");
    if (source === "instance") return t("workspace_settings.settings.workflow.source_instance");
    return t("workspace_settings.settings.workflow.source_default");
  };

  const save = async (key: TWorkflowSettingKey, value: unknown) => {
    try {
      const updated = await workflowSettingsService.update(workspaceSlug, key, value);
      setItems((current) => current.map((item) => (item.key === key ? updated : item)));
      setStatus("saved");
    } catch {
      setStatus("error");
    }
  };

  if (notInPlan) {
    return (
      <p className="text-body-sm-regular text-secondary">{t("workspace_settings.settings.workflow.not_in_plan")}</p>
    );
  }

  return (
    <div className="flex flex-col divide-y divide-subtle">
      {items.map((item) => {
        if (item.key === "state_rollup") {
          const enabled = (item.value as { enabled: boolean }).enabled;
          return (
            <div key={item.key} className="flex items-start justify-between gap-4 py-4">
              <div className="flex flex-col gap-1">
                <label className="text-body-sm-medium text-primary" htmlFor="workflow-rollup">
                  {t("workspace_settings.settings.workflow.rollup_label")}
                </label>
                <span className="text-body-xs-regular text-tertiary">
                  {t("workspace_settings.settings.workflow.rollup_help")}
                </span>
                <span className="text-body-xs-regular text-tertiary">{sourceLabel(item.source)}</span>
              </div>
              <input
                id="workflow-rollup"
                type="checkbox"
                checked={enabled}
                onChange={(event) => save("state_rollup", { enabled: event.target.checked })}
              />
            </div>
          );
        }

        if (item.key === "auto_close") {
          return (
            <div key={item.key} className="flex items-start justify-between gap-4 py-4">
              <div className="flex flex-col gap-1">
                <label className="text-body-sm-medium text-primary" htmlFor="workflow-auto-close">
                  {t("workspace_settings.settings.workflow.auto_close_label")}
                </label>
                <span className="text-body-xs-regular text-tertiary">
                  {t("workspace_settings.settings.workflow.auto_close_help")}
                </span>
                <span className="text-body-xs-regular text-tertiary">{sourceLabel(item.source)}</span>
              </div>
              <input
                id="workflow-auto-close"
                type="number"
                min={0}
                max={AUTO_CLOSE_MAX_MONTHS}
                defaultValue={item.value as number}
                className="w-20 rounded-md border border-subtle px-2 py-1 text-right"
                onBlur={(event) => {
                  const months = Number(event.target.value);
                  // out of range or not whole: keep the stored value and do not send it
                  if (!Number.isInteger(months) || months < 0 || months > AUTO_CLOSE_MAX_MONTHS) {
                    event.target.value = String(item.value);
                    setStatus("error");
                    return;
                  }
                  if (months !== item.value) save("auto_close", months);
                }}
              />
            </div>
          );
        }

        // blocked_gate: shown, never editable
        return (
          <div key={item.key} className="flex items-start justify-between gap-4 py-4">
            <div className="flex flex-col gap-1">
              <span className="text-body-sm-medium text-primary">
                {t("workspace_settings.settings.workflow.blocked_label")}
              </span>
              <span className="text-body-xs-regular text-tertiary">
                {t("workspace_settings.settings.workflow.blocked_help")}
              </span>
            </div>
            <span className="text-body-xs-medium text-secondary">
              {t("workspace_settings.settings.workflow.always_on")}
            </span>
          </div>
        );
      })}
      {status === "saved" && (
        <p className="text-body-xs-regular text-success-primary">{t("workspace_settings.settings.workflow.saved")}</p>
      )}
      {status === "error" && (
        <p className="text-body-xs-regular text-danger-primary">
          {t("workspace_settings.settings.workflow.save_error")}
        </p>
      )}
    </div>
  );
});
