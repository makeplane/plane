/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
// plane imports
import { ESTIMATE_CURRENCIES } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { TEstimateCurrency } from "@plane/types";
import { renderFormattedPayloadDate } from "@plane/utils";
// hooks
import { useWorkspaceFeatureFlag } from "@/hooks/use-workspace-feature-flag";
// services
import memberRateService from "@/services/member-rate.service";
import type { TMemberHourlyRate } from "@/services/member-rate.service";

/** The rates the current user may read. `data` stays empty when the plan or the role does not allow any. */
export const useMemberHourlyRates = (workspaceSlug: string | undefined) => {
  const isEnabled = useWorkspaceFeatureFlag(workspaceSlug)("member_hourly_rate");

  return useSWR(
    isEnabled && workspaceSlug ? `MEMBER_HOURLY_RATES_${workspaceSlug}` : null,
    () => memberRateService.fetchRates(workspaceSlug as string),
    // a member who administers no project is refused, asking again would not change that
    { shouldRetryOnError: false }
  );
};

/** The rate in force today, from a member's rates listed newest first. */
export const currentRate = (rates: TMemberHourlyRate[]) => {
  const today = renderFormattedPayloadDate(new Date()) ?? "";
  return rates.find((rate) => rate.effective_from <= today);
};

/** The rates in force today: one per currency, or only the newest without several currencies. */
export const currentRates = (rates: TMemberHourlyRate[], isMultiCurrency: boolean) => {
  const groups = isMultiCurrency
    ? ESTIMATE_CURRENCIES.map((code) => rates.filter((rate) => rate.currency === code))
    : [rates];
  return groups.flatMap((group) => currentRate(group) ?? []);
};

/** The names cost estimates use for the currencies. */
export const useRateCurrencyLabel = () => {
  const { t } = useTranslation();
  return (currency: TEstimateCurrency) => t(`project_settings.estimates.currencies.${currency}`);
};

export const formatRateAmount = (amount: string) => Number(amount).toLocaleString("en-US");
