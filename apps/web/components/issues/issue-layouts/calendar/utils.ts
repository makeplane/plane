/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TIssue } from "@plane/types";

// Intl knows Ukrainian as "uk"; the app stores it as "ua"
export const getIntlLocale = (locale: string) => (locale === "ua" ? "uk" : locale);

// Chrome has no Georgian date data, and Intl silently formats in English when a locale is missing
export const isIntlLocaleSupported = (intlLocale: string) =>
  Intl.DateTimeFormat.supportedLocalesOf(intlLocale).length > 0;

export const formatIntlDate = (date: Date, locale: string, options: Intl.DateTimeFormatOptions) =>
  date.toLocaleDateString(getIntlLocale(locale), options);

export const formatIntlMonthRange = (from: Date, to: Date, locale: string) =>
  new Intl.DateTimeFormat(getIntlLocale(locale), { month: "short", year: "numeric" }).formatRange(from, to);

export const getDayLabels = (date: Date, isToday: boolean, locale: string, shortMonth: string) => {
  const day = date.getDate();
  if (day !== 1) return { day };
  // today's number sits in a circle, so its month stays a separate label
  if (isToday || !isIntlLocaleSupported(getIntlLocale(locale))) return { month: shortMonth, day };
  return { day: formatIntlDate(date, locale, { month: "short", day: "numeric" }) };
};

export const handleDragDrop = async (
  issueId: string,
  sourceDate: string,
  destinationDate: string,
  workspaceSlug: string | undefined,
  projectId: string | undefined,
  updateIssue?: (projectId: string, issueId: string, data: Partial<TIssue>) => Promise<void>
) => {
  if (!workspaceSlug || !projectId || !updateIssue) return;

  if (sourceDate === destinationDate) return;

  const updatedIssue = {
    id: issueId,
    target_date: destinationDate,
  };

  return await updateIssue(projectId, updatedIssue.id, updatedIssue);
};
