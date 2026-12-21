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

import { BillingEmptyState, BillingNav, BillingRTLFrame, BillingSection } from "../components/billing-layout";
import { getErrorMessage } from "../utils";

const AUTO_CLOSE_MAX_MONTHS = 12;

const SOURCE_LABELS: Record<TWorkflowSettingDefault["source"], string> = {
  instance: "تنظیم‌شده برای نمونه",
  default: "پیش‌فرض داخلی",
};

export default function BillingWorkflowPage() {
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
      setMessage("ذخیره شد");
    } catch (err) {
      setMessage(getErrorMessage(err, "تغییر ذخیره نشد"));
    }
  };

  return (
    <BillingRTLFrame
      title="گردش کار"
      description="پیش‌فرض اتوماسیون‌های گردش کار برای نمونه. هر ورک‌اسپیس می‌تواند در محدودهٔ مجاز خودش را تغییر دهد."
    >
      <BillingNav />
      {error ? (
        <BillingEmptyState message={getErrorMessage(error, "بارگذاری تنظیمات گردش کار ناموفق بود")} />
      ) : isLoading ? (
        <BillingEmptyState message="در حال بارگذاری تنظیمات گردش کار…" />
      ) : (
        <BillingSection title="پیش‌فرض‌های نمونه">
          <div className="flex flex-col divide-y divide-subtle">
            {items.map((item) => {
              if (item.key === "state_rollup") {
                const enabled = (item.value as { enabled: boolean }).enabled;
                return (
                  <div key={item.key} className="flex items-start justify-between gap-4 py-3">
                    <div className="flex flex-col gap-1">
                      <span className="text-body-sm-medium text-primary">جابه‌جایی آیتم والد با زیرآیتم‌ها</span>
                      <span className="text-body-xs-regular text-tertiary">{SOURCE_LABELS[item.source]}</span>
                    </div>
                    <Switch
                      size="sm"
                      checked={enabled}
                      onCheckedChange={(checked) => save("state_rollup", { enabled: checked })}
                      aria-label="جابه‌جایی آیتم والد با زیرآیتم‌ها"
                    />
                  </div>
                );
              }

              if (item.key === "auto_close") {
                return (
                  <div key={item.key} className="flex items-start justify-between gap-4 py-3">
                    <div className="flex flex-col gap-1">
                      <span className="text-body-sm-medium text-primary">بستن خودکار پس از (ماه)</span>
                      <span className="text-body-xs-regular text-tertiary">
                        صفر یعنی خاموش. پروژه‌ای که دورهٔ خودش را دارد، همان را نگه می‌دارد.
                      </span>
                      <span className="text-body-xs-regular text-tertiary">{SOURCE_LABELS[item.source]}</span>
                    </div>
                    <input
                      type="number"
                      aria-label="بستن خودکار پس از (ماه)"
                      min={0}
                      max={AUTO_CLOSE_MAX_MONTHS}
                      defaultValue={item.value as number}
                      className="w-20 rounded-md border border-subtle px-2 py-1 text-right"
                      onBlur={(event) => {
                        const months = Number(event.target.value);
                        if (!Number.isInteger(months) || months < 0 || months > AUTO_CLOSE_MAX_MONTHS) {
                          event.target.value = String(item.value);
                          setMessage(`عدد باید از ۰ تا ${AUTO_CLOSE_MAX_MONTHS} باشد`);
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
                    <span className="text-body-sm-medium text-primary">آیتم‌های مسدود شروع یا تکمیل نمی‌شوند</span>
                    <span className="text-body-xs-regular text-tertiary">
                      این قاعده توسط محصول تعیین شده و قابل تغییر نیست.
                    </span>
                  </div>
                  <span className="text-body-xs-medium text-secondary">همیشه فعال</span>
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
