/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { DateRangeSelect } from "@plane/blocks/property-select";
import type { TBillingRevenueRange } from "@plane/types";
import { cn } from "@plane/utils";
import { useAdminLanguage } from "@/hooks/use-admin-language";
import type { TAdminMessageKey } from "@/i18n/admin-messages";
import type { TRevenueSelection } from "@/lib/analytics-range";

const PRESETS: { range: TBillingRevenueRange; labelKey: TAdminMessageKey }[] = [
  { range: "week", labelKey: "analytics.range_week" },
  { range: "month", labelKey: "analytics.range_month" },
  { range: "3m", labelKey: "analytics.range_3" },
  { range: "6m", labelKey: "analytics.range_6" },
];

type Props = {
  value: TRevenueSelection;
  onChange: (value: TRevenueSelection) => void;
};

export function RevenueRangeSelect({ value, onChange }: Props) {
  const { t, language } = useAdminLanguage();
  const custom = "range" in value ? null : value;

  return (
    <div className="flex flex-wrap items-center gap-2">
      <div className="rounded-custom flex items-center border border-subtle bg-layer-1 p-0.5">
        {PRESETS.map((preset) => {
          const isActive = "range" in value && value.range === preset.range;
          return (
            <button
              key={preset.range}
              type="button"
              aria-pressed={isActive}
              onClick={() => onChange({ range: preset.range })}
              className={cn("text-caption rounded-xs px-3 py-1 font-medium transition-colors", {
                "bg-accent-subtle text-accent-primary": isActive,
                "text-secondary hover:bg-layer-2 hover:text-primary": !isActive,
              })}
            >
              {t(preset.labelKey)}
            </button>
          );
        })}
      </div>
      <DateRangeSelect
        variant="select-md"
        calendarSystem={language === "fa" ? "persian" : "gregorian"}
        value={{ from: custom?.from ?? null, to: custom?.to ?? null }}
        onChange={({ from, to }) => {
          if (from && to) onChange({ from, to });
        }}
        maxDate={new Date()}
        placeholder={t("analytics.range_custom")}
      />
    </div>
  );
}
