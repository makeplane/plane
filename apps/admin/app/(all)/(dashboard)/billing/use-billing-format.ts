/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useAdminLanguage } from "@/hooks/use-admin-language";
import { formatDateTime, formatHourRange, formatNumber, formatToman } from "./utils";

/**
 * Billing formatters bound to the admin language: Persian digits and Jalali-style locale for FA,
 * Western digits and en-US for EN. Components call this instead of the raw helpers so the
 * output follows the language switch.
 */
export function useBillingFormat() {
  const { language, t, locale } = useAdminLanguage();

  return {
    language,
    t,
    locale,
    formatNumber: (value: number | null | undefined) => formatNumber(value, locale),
    formatToman: (value: number | null | undefined) => formatToman(value, locale),
    formatDateTime: (value: string | null | undefined) => formatDateTime(value, locale),
    formatHourRange: (startHour: number, endHour: number) =>
      formatHourRange(startHour, endHour, { to: t("billing.hours.to"), overnight: t("billing.hours.overnight") }),
    /** Labels for the shared Pagination component, in the current language. */
    paginationLabels: {
      root: t("common.pagination.root"),
      previous: t("common.pagination.previous"),
      next: t("common.pagination.next"),
      page: (page: number) => t("common.pagination.page", { page: formatNumber(page, locale) }),
      perPageValue: (pageSize: number) => formatNumber(pageSize, locale),
      perPage: t("common.pagination.per_page"),
    },
  };
}
