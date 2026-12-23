/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { Check, ChevronDown, ChevronUp } from "lucide-react";
import type { TPlanComparisonRow, TPublicPlan } from "@plane/types";
import { formatNumber } from "../../app/(all)/billing/constants";

const differs = (row: TPlanComparisonRow, plans: TPublicPlan[]) =>
  new Set(plans.map((plan) => JSON.stringify(row.values[plan.code]))).size > 1;

function Cell({ row, planCode }: { row: TPlanComparisonRow; planCode: string }) {
  const value = row.values[planCode];
  if (!value?.enabled)
    return (
      <>
        <span aria-hidden className="text-placeholder">
          —
        </span>
        <span className="sr-only">ندارد</span>
      </>
    );
  if (value.limit !== null)
    return <span className="text-secondary">{`تا ${formatNumber(value.limit)} ${row.unit_label}`.trim()}</span>;
  return (
    <>
      <Check aria-hidden className="mx-auto size-4 text-success-primary" />
      <span className="sr-only">دارد</span>
    </>
  );
}

/** What differs between the plans is shown; what every plan has in common is folded away. */
export function ComparisonTable({ plans, rows }: { plans: TPublicPlan[]; rows: TPlanComparisonRow[] }) {
  const [showCommon, setShowCommon] = useState(false);
  const different = rows.filter((row) => differs(row, plans));
  // a feature no plan on sale has is nothing to offer
  const common = rows.filter((row) => !differs(row, plans) && plans.some((plan) => row.values[plan.code]?.enabled));
  // with a single plan there is nothing to tell apart, so nothing to fold away
  const canFold = plans.length > 1 && common.length > 0;
  const shown = !canFold || showCommon ? [...different, ...common] : different;

  if (different.length + common.length === 0) return null;

  return (
    <div className="flex flex-col gap-4 rounded-lg border border-subtle bg-layer-2 p-6">
      <h2 className="text-h5-medium text-primary">{plans.length > 1 ? "مقایسهٔ امکانات پلن‌ها" : "امکانات پلن"}</h2>
      <div className="overflow-x-auto">
        <table className="w-full text-start text-caption-md-regular">
          <thead>
            <tr className="border-b border-subtle">
              <th className="py-3 pe-4 text-start text-caption-md-medium text-tertiary">قابلیت</th>
              {plans.map((plan) => (
                <th key={plan.code} className="px-4 py-3 text-center text-caption-md-medium text-secondary">
                  {plan.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-subtle">
            {shown.map((row) => (
              <tr key={row.code}>
                <td className="py-3 pe-4">
                  <span className="text-body-xs-medium text-secondary">{row.name}</span>
                  {row.description && <p className="mt-1 text-tertiary">{row.description}</p>}
                </td>
                {plans.map((plan) => (
                  <td key={plan.code} className="px-4 py-3 text-center">
                    <Cell row={row} planCode={plan.code} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {canFold && (
        <button
          type="button"
          aria-expanded={showCommon}
          onClick={() => setShowCommon(!showCommon)}
          className="flex items-center gap-1.5 self-start text-body-xs-medium text-accent-primary"
        >
          {showCommon ? <ChevronUp className="size-4" /> : <ChevronDown className="size-4" />}
          {`${formatNumber(common.length)} امکان مشترک در همهٔ پلن‌ها`}
        </button>
      )}
    </div>
  );
}
