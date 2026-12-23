/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { BILLING_TERMS, BillingService } from "@plane/services";
import type { TPlanTerm } from "@plane/types";
import { Button } from "@makeplane/propel/components/button";
import { InputField } from "@makeplane/propel/components/input-field";
import { setToast } from "@plane/blocks/toast";

import { useBillingFormat } from "../use-billing-format";
import { getErrorMessage } from "../utils";
import { BillingSection } from "./billing-layout";

const MAX_PERCENT = 90;
// one month is the full price the other terms are measured against
const FIXED_MONTHS = 1;

const isPercent = (value: string) => /^\d+$/.test(value) && Number(value) <= MAX_PERCENT;

/** The discount of each purchase term. One table for every plan. */
export function TermDiscounts() {
  const { t, formatNumber } = useBillingFormat();
  const { data, error, mutate } = useSWR(BILLING_TERMS, () => BillingService.terms());
  const [edits, setEdits] = useState<Record<number, string>>({});
  const [isSaving, setIsSaving] = useState(false);

  const terms: TPlanTerm[] = data?.terms ?? [];
  const valueOf = (term: TPlanTerm) => edits[term.months] ?? String(term.discount_percent);
  const editable = terms.filter((term) => term.months !== FIXED_MONTHS);
  const isValid = editable.every((term) => isPercent(valueOf(term)));
  const isChanged = editable.some((term) => valueOf(term) !== String(term.discount_percent));

  const save = async () => {
    setIsSaving(true);
    try {
      const saved = await BillingService.updateTerms({
        terms: editable.map((term) => ({ months: term.months, discount_percent: Number(valueOf(term)) })),
      });
      await mutate(saved, { revalidate: false });
      setEdits({});
      setToast({ type: "success", title: t("plans.saved_title"), message: t("plans.terms.saved") });
    } catch (saveError) {
      setToast({
        type: "error",
        title: t("plans.save_failed_title"),
        message: getErrorMessage(saveError, t("plans.terms.save_failed")),
      });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <BillingSection title={t("plans.terms.title")}>
      <p className="text-body-sm-regular text-tertiary">{t("plans.terms.description")}</p>
      {error && (
        <p role="alert" className="text-body-sm-regular text-secondary">
          {getErrorMessage(error, t("plans.terms.load_failed"))}
        </p>
      )}
      {terms.length > 0 && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {terms.map((term) => (
              <InputField
                key={term.months}
                id={`term-${term.months}`}
                name={`term-${term.months}`}
                size="lg"
                orientation="vertical"
                label={t("plans.terms.months", { count: formatNumber(term.months) })}
                type="number"
                disabled={term.months === FIXED_MONTHS}
                value={valueOf(term)}
                onChange={(event) => setEdits({ ...edits, [term.months]: event.target.value })}
              />
            ))}
          </div>
          <div>
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              label={t("common.save")}
              loading={isSaving}
              disabled={!isValid || !isChanged || isSaving}
              onClick={save}
            />
          </div>
        </>
      )}
    </BillingSection>
  );
}
