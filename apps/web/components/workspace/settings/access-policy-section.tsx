/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo, useState } from "react";
import useSWR from "swr";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Switch } from "@makeplane/propel/components/switch";
import { changedAccessRows, isWorkspaceCellOn, ACCESS_ADMIN_ROLE, WorkspaceService } from "@plane/services";
import type { TAccessCapability, TAccessRole, TWorkspaceAccessPolicyRow } from "@plane/types";
import { useTranslation } from "@plane/i18n";

const workspaceService = new WorkspaceService();

/** Column order follows the matrix in the design: admin, manager, member, guest. */
const ROLE_COLUMNS: { role: TAccessRole; labelKey: string }[] = [
  { role: 20, labelKey: "workspace_settings.settings.access.roles.admin" },
  { role: 18, labelKey: "workspace_settings.settings.access.roles.manager" },
  { role: 15, labelKey: "workspace_settings.settings.access.roles.member" },
  { role: 5, labelKey: "workspace_settings.settings.access.roles.guest" },
];

/** Each capability's label key, in display order. */
const CAPABILITY_ROWS: { capability: TAccessCapability; labelKey: string }[] = [
  { capability: "work_item.delete", labelKey: "workspace_settings.settings.access.capabilities.work_item_delete" },
  {
    capability: "work_item.cancel_estimate",
    labelKey: "workspace_settings.settings.access.capabilities.work_item_cancel_estimate",
  },
  { capability: "work_item.rename", labelKey: "workspace_settings.settings.access.capabilities.work_item_rename" },
  { capability: "intake.decide", labelKey: "workspace_settings.settings.access.capabilities.intake_decide" },
  {
    capability: "intake.withdraw_own",
    labelKey: "workspace_settings.settings.access.capabilities.intake_withdraw_own",
  },
  {
    capability: "time_log.edit_others",
    labelKey: "workspace_settings.settings.access.capabilities.time_log_edit_others",
  },
  { capability: "project.create", labelKey: "workspace_settings.settings.access.capabilities.project_create" },
  { capability: "workspace.invite", labelKey: "workspace_settings.settings.access.capabilities.workspace_invite" },
  {
    capability: "workspace.theme.manage",
    labelKey: "workspace_settings.settings.access.capabilities.workspace_theme_manage",
  },
  { capability: "page.delete", labelKey: "workspace_settings.settings.access.capabilities.page_delete" },
  { capability: "cycle.delete", labelKey: "workspace_settings.settings.access.capabilities.cycle_delete" },
  { capability: "module.delete", labelKey: "workspace_settings.settings.access.capabilities.module_delete" },
  { capability: "work_item.archive", labelKey: "workspace_settings.settings.access.capabilities.work_item_archive" },
  { capability: "page.create", labelKey: "workspace_settings.settings.access.capabilities.page_create" },
  { capability: "label.manage", labelKey: "workspace_settings.settings.access.capabilities.label_manage" },
  { capability: "state.manage", labelKey: "workspace_settings.settings.access.capabilities.state_manage" },
  { capability: "estimate.manage", labelKey: "workspace_settings.settings.access.capabilities.estimate_manage" },
  {
    capability: "project.members.manage",
    labelKey: "workspace_settings.settings.access.capabilities.project_members_manage",
  },
  { capability: "team.manage", labelKey: "workspace_settings.settings.access.capabilities.team_manage" },
  { capability: "data.export", labelKey: "workspace_settings.settings.access.capabilities.data_export" },
];

type TProps = { workspaceSlug: string };

export function WorkspaceAccessPolicySection({ workspaceSlug }: TProps) {
  const { t } = useTranslation();
  const { data, error, isLoading, mutate } = useSWR(["workspace-access-policy", workspaceSlug], () =>
    workspaceService.getAccessPolicy(workspaceSlug)
  );
  // Local edits stay in `draft` until saved; `null` means nothing is pending.
  const [draft, setDraft] = useState<TWorkspaceAccessPolicyRow[] | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const original = useMemo<TWorkspaceAccessPolicyRow[]>(() => data?.rows ?? [], [data]);
  const edited = draft ?? original;
  const changed = useMemo(() => changedAccessRows(original, edited), [original, edited]);

  const findCell = (capability: TAccessCapability, role: TAccessRole) =>
    edited.find((row) => row.capability === capability && row.role === role);

  const toggle = (capability: TAccessCapability, role: TAccessRole) => {
    const cell = findCell(capability, role);
    // The admin role is fixed, and a cell the instance has closed cannot be opened here.
    if (!cell || role === ACCESS_ADMIN_ROLE || !cell.ceiling) return;
    setSaveError(null);
    setDraft(
      edited.map((row) =>
        row.capability === capability && row.role === role ? Object.assign({}, row, { allowed: !row.allowed }) : row
      )
    );
  };

  const handleSave = async () => {
    if (changed.length === 0) return;
    setSaving(true);
    setSaveError(null);
    try {
      await workspaceService.updateAccessPolicy(workspaceSlug, changed);
      setDraft(null);
      await mutate();
    } catch (err) {
      const message = (err as { error?: string } | undefined)?.error;
      setSaveError(message ?? t("workspace_settings.settings.access.save_failed"));
    } finally {
      setSaving(false);
    }
  };

  if (isLoading) {
    return <p className="text-13 text-tertiary">{t("workspace_settings.settings.access.loading")}</p>;
  }

  if (error || !data) {
    return <p className="text-13 text-danger-primary">{t("workspace_settings.settings.access.load_failed")}</p>;
  }

  if (!data.enabled) {
    return <p className="text-13 text-tertiary">{t("workspace_settings.settings.access.disabled_notice")}</p>;
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="text-13 text-secondary">{t("workspace_settings.settings.access.description")}</p>

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-13">
          <thead>
            <tr className="border-b border-subtle text-tertiary">
              <th scope="col" className="px-3 py-2 text-start font-medium">
                {t("workspace_settings.settings.access.capability_column")}
              </th>
              {ROLE_COLUMNS.map((column) => (
                <th key={column.role} scope="col" className="px-3 py-2 text-center font-medium">
                  {t(column.labelKey)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {CAPABILITY_ROWS.map((item) => (
              <tr key={item.capability} className="border-b border-subtle">
                <th scope="row" className="font-normal px-3 py-2 text-start text-primary">
                  {t(item.labelKey)}
                </th>
                {ROLE_COLUMNS.map((column) => {
                  const cell = findCell(item.capability, column.role);
                  const isAdmin = column.role === ACCESS_ADMIN_ROLE;
                  const locked = isAdmin || !cell?.ceiling;
                  return (
                    <td key={column.role} className="px-3 py-2 text-center">
                      <Switch
                        size="sm"
                        checked={isAdmin ? true : cell ? isWorkspaceCellOn(cell) : false}
                        disabled={locked || saving}
                        onCheckedChange={() => toggle(item.capability, column.role)}
                        aria-label={`${t(item.labelKey)} · ${t(column.labelKey)}`}
                        title={
                          !isAdmin && cell && !cell.ceiling
                            ? t("workspace_settings.settings.access.ceiling_locked")
                            : undefined
                        }
                      />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {saveError && (
        <p role="alert" className="text-13 text-danger-primary">
          {saveError}
        </p>
      )}

      <div className="flex items-center justify-end gap-2">
        {draft && (
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setDraft(null)}
            disabled={saving}
            label={t("workspace_settings.settings.access.discard")}
            stretch="auto"
          />
        )}
        <Button
          variant="primary"
          size="sm"
          onClick={handleSave}
          disabled={changed.length === 0 || saving}
          label={saving ? t("workspace_settings.settings.access.saving") : t("workspace_settings.settings.access.save")}
          stretch="auto"
        />
      </div>
    </div>
  );
}
