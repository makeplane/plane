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
