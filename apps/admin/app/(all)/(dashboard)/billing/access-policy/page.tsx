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

import { BillingEmptyState, BillingNav, BillingRTLFrame, BillingSection } from "../components/billing-layout";
import { getErrorMessage } from "../utils";

const PAGE_TITLE = "ماتریس دسترسی نقش‌ها";
const PAGE_DESCRIPTION =
  "سقف دسترسی هر نقش روی کل نمونه. ورک‌اسپیس‌ها فقط می‌توانند کمتر از این سقف محدود کنند. نقش ادمین همیشه فعال است.";

const CAPABILITY_LABELS: Record<TAccessCapability, string> = {
  "work_item.delete": "حذف کار",
  "work_item.cancel_estimate": "لغو یا تغییر تخمین کار",
  "work_item.rename": "تغییر عنوان کار",
  "intake.decide": "تصمیم‌گیری روی ورودی‌ها",
  "intake.withdraw_own": "پس‌گرفتن ورودی خود",
  "time_log.edit_others": "ویرایش ثبت زمان دیگران",
  "project.create": "ساخت پروژه",
  "workspace.invite": "دعوت عضو به ورک‌اسپیس",
  "workspace.theme.manage": "مدیریت تم ورک‌اسپیس",
  "page.delete": "حذف صفحه",
};

/** Column order follows the matrix in the design: admin, manager, member, guest. */
const ROLE_COLUMNS: { role: TAccessRole; label: string }[] = [
  { role: 20, label: "ادمین" },
  { role: 18, label: "مدیر پروژه" },
  { role: 15, label: "عضو" },
  { role: 5, label: "مهمان" },
];

const CAPABILITY_ORDER = Object.keys(CAPABILITY_LABELS) as TAccessCapability[];

export default function BillingAccessPolicyPage() {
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
      setSaveError(getErrorMessage(err, "ذخیرهٔ ماتریس دسترسی ناموفق بود."));
    } finally {
      setSaving(false);
    }
  };

  const actions = (
    <div className="flex items-center gap-2">
      {draft && (
        <Button
          variant="secondary"
          size="sm"
          onClick={() => setDraft(null)}
          disabled={saving}
          label="لغو تغییرات"
          stretch="auto"
        />
      )}
      <Button
        variant="primary"
        size="sm"
        onClick={handleSave}
        disabled={changed.length === 0 || saving}
        label={saving ? "در حال ذخیره…" : "ذخیره"}
        stretch="auto"
      />
    </div>
  );

  if (isLoading) {
    return (
      <BillingRTLFrame title={PAGE_TITLE} description={PAGE_DESCRIPTION}>
        <BillingNav />
        <BillingEmptyState message="در حال بارگذاری ماتریس دسترسی…" />
      </BillingRTLFrame>
    );
  }

  if (error) {
    return (
      <BillingRTLFrame title={PAGE_TITLE} description={PAGE_DESCRIPTION}>
        <BillingNav />
        <BillingEmptyState message={getErrorMessage(error, "بارگذاری ماتریس دسترسی ناموفق بود.")} />
      </BillingRTLFrame>
    );
  }

  return (
    <BillingRTLFrame title={PAGE_TITLE} description={PAGE_DESCRIPTION} actions={actions}>
      <BillingNav />

      {saveError && (
        <p role="alert" className="text-13 text-danger-primary">
          {saveError}
        </p>
      )}

      <BillingSection title="سقف دسترسی بر اساس نقش">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-13">
            <thead>
              <tr className="border-b border-subtle text-tertiary">
                <th scope="col" className="px-3 py-2 text-start font-medium">
                  قابلیت
                </th>
                {ROLE_COLUMNS.map((column) => (
                  <th key={column.role} scope="col" className="px-3 py-2 text-center font-medium">
                    {column.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {CAPABILITY_ORDER.map((capability) => (
                <tr key={capability} className="border-b border-subtle">
                  <th scope="row" className="font-normal px-3 py-2 text-start text-primary">
                    <span className="block">{CAPABILITY_LABELS[capability]}</span>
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
                          aria-label={`${CAPABILITY_LABELS[capability]} برای ${column.label}`}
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
