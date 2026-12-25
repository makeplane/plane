/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo, useState } from "react";
import useSWR from "swr";
import { ACCESS_ADMIN_ROLE, BILLING_ACCESS_POLICY, BillingService, changedAccessRows } from "@plane/services";
import type { TAccessCapability, TAccessRole, TInstanceAccessPolicyRow } from "@plane/types";
import { Button } from "@makeplane/propel/components/button";
import { Switch } from "@makeplane/propel/components/switch";
import type { TAdminMessageKey } from "@/i18n/admin-messages";

import { BillingEmptyState, BillingRTLFrame, BillingSection } from "../billing/components/billing-layout";
import { useBillingFormat } from "../billing/use-billing-format";
import { getErrorMessage } from "../billing/utils";

const CAPABILITY_LABEL_KEYS: Record<TAccessCapability, TAdminMessageKey> = {
  "work_item.delete": "access.cap.work_item_delete",
  "work_item.cancel_estimate": "access.cap.work_item_cancel_estimate",
  "work_item.rename": "access.cap.work_item_rename",
  "intake.decide": "access.cap.intake_decide",
  "intake.withdraw_own": "access.cap.intake_withdraw_own",
  "time_log.edit_others": "access.cap.time_log_edit_others",
  "project.create": "access.cap.project_create",
  "workspace.invite": "access.cap.workspace_invite",
  "workspace.theme.manage": "access.cap.workspace_theme_manage",
  "page.delete": "access.cap.page_delete",
  "cycle.delete": "access.cap.cycle_delete",
  "module.delete": "access.cap.module_delete",
  "work_item.archive": "access.cap.work_item_archive",
  "page.create": "access.cap.page_create",
  "label.manage": "access.cap.label_manage",
  "state.manage": "access.cap.state_manage",
  "estimate.manage": "access.cap.estimate_manage",
  "project.members.manage": "access.cap.project_members_manage",
  "team.manage": "access.cap.team_manage",
  "ai.quota.manage": "access.cap.ai_quota_manage",
  "data.export": "access.cap.data_export",
};

/** Column order follows the matrix in the design: admin, manager, member, guest. */
const ROLE_COLUMNS: { role: TAccessRole; labelKey: TAdminMessageKey }[] = [
  { role: 20, labelKey: "access.role.admin" },
  { role: 18, labelKey: "access.role.manager" },
  { role: 15, labelKey: "access.role.member" },
  { role: 5, labelKey: "access.role.guest" },
];

const CAPABILITY_ORDER = Object.keys(CAPABILITY_LABEL_KEYS) as TAccessCapability[];

export default function AccessPolicyPage() {
  const { t } = useBillingFormat();
  const { data, error, isLoading, mutate } = useSWR(BILLING_ACCESS_POLICY, () => BillingService.getAccessPolicy());
  // Local edits stay in `draft` until the user saves; `null` means nothing is pending.
  const [draft, setDraft] = useState<TInstanceAccessPolicyRow[] | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const original = useMemo<TInstanceAccessPolicyRow[]>(() => data?.rows ?? [], [data]);
  const edited = draft ?? original;
  const changed = useMemo(() => changedAccessRows(original, edited), [original, edited]);

  const valueOf = (capability: TAccessCapability, role: TAccessRole) =>
    edited.find((row) => row.capability === capability && row.role === role)?.allowed ?? false;

  const toggle = (capability: TAccessCapability, role: TAccessRole) => {
    if (role === ACCESS_ADMIN_ROLE) return;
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
      await BillingService.updateAccessPolicy(changed);
      setDraft(null);
      await mutate();
    } catch (err) {
      setSaveError(getErrorMessage(err, t("access.save_failed")));
    } finally {
      setSaving(false);
    }
  };

  const pageTitle = t("access.title");
  const pageDescription = t("access.description");

  const actions = (
    <div className="flex items-center gap-2">
      {draft && (
        <Button
          variant="secondary"
          size="sm"
          onClick={() => setDraft(null)}
          disabled={saving}
          label={t("access.discard")}
          stretch="auto"
        />
      )}
      <Button
        variant="primary"
        size="sm"
        onClick={handleSave}
        disabled={changed.length === 0 || saving}
        label={saving ? t("access.saving") : t("access.save")}
        stretch="auto"
      />
    </div>
  );

  if (isLoading) {
    return (
      <BillingRTLFrame title={pageTitle} description={pageDescription}>
        <BillingEmptyState message={t("access.loading")} />
      </BillingRTLFrame>
    );
  }

  if (error) {
    return (
      <BillingRTLFrame title={pageTitle} description={pageDescription}>
        <BillingEmptyState message={getErrorMessage(error, t("access.load_failed"))} />
      </BillingRTLFrame>
    );
  }

  return (
    <BillingRTLFrame title={pageTitle} description={pageDescription} actions={actions}>
      {saveError && (
        <p role="alert" className="text-13 text-danger-primary">
          {saveError}
        </p>
      )}

      <BillingSection title={t("access.section")}>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-13">
            <thead>
              <tr className="border-b border-subtle text-tertiary">
                <th scope="col" className="px-3 py-2 text-start font-medium">
                  {t("access.col.capability")}
                </th>
                {ROLE_COLUMNS.map((column) => (
                  <th key={column.role} scope="col" className="px-3 py-2 text-center font-medium">
                    {t(column.labelKey)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {CAPABILITY_ORDER.map((capability) => (
                <tr key={capability} className="border-b border-subtle">
                  <th scope="row" className="font-normal px-3 py-2 text-start text-primary">
                    <span className="block">{t(CAPABILITY_LABEL_KEYS[capability])}</span>
                    <span className="font-mono text-11 text-tertiary">{capability}</span>
                  </th>
                  {ROLE_COLUMNS.map((column) => {
                    const isAdmin = column.role === ACCESS_ADMIN_ROLE;
                    return (
                      <td key={column.role} className="px-3 py-2 text-center">
                        <Switch
                          size="sm"
                          checked={isAdmin ? true : valueOf(capability, column.role)}
                          disabled={isAdmin || saving}
                          onCheckedChange={() => toggle(capability, column.role)}
                          aria-label={t("access.aria", {
                            capability: t(CAPABILITY_LABEL_KEYS[capability]),
                            role: t(column.labelKey),
                          })}
                        />
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </BillingSection>
    </BillingRTLFrame>
  );
}
