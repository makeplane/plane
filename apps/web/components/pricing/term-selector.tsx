/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TPlanTerm } from "@plane/types";
import { termLabel } from "@/helpers/billing-pricing";
import { formatNumber } from "../../app/(all)/billing/constants";

type Props = {
  terms: TPlanTerm[];
  value: number;
  onChange: (months: number) => void;
};

/** How many months to pay for. A plan sold by one month only has nothing to choose. */
export function TermSelector({ terms, value, onChange }: Props) {
  if (terms.length < 2) return null;

  return (
    <div className="flex flex-col gap-2">
      <span className="text-body-xs-medium text-secondary">مدت خرید</span>
      <div role="group" aria-label="مدت خرید" className="grid grid-cols-3 gap-2 sm:grid-cols-6">
        {terms.map((term) => (
          <button
            key={term.months}
            type="button"
            aria-pressed={value === term.months}
            onClick={() => onChange(term.months)}
            className={`flex min-h-14 flex-col items-center justify-center gap-0.5 rounded-md border px-2 py-1.5 ${
              value === term.months ? "border-accent-strong bg-accent-subtle" : "border-subtle bg-layer-2"
            }`}
          >
            <span className="text-body-xs-medium text-primary">{termLabel(term.months)}</span>
            {term.discount_percent > 0 && (
              <span className="text-caption-sm-medium text-success-primary">
                {`${formatNumber(term.discount_percent)}٪ تخفیف`}
              </span>
            )}
          </button>
        ))}
      </div>
    </div>
  );
}
