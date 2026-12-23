/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/** Catalogue code of the charts flag (registered by billing migration 0012). */
export const ANALYTICS_FLAG_CODE = "analytics";

/** The tabs a plan leaves open. The overview stays without charts, because it holds the task report. */
export const analyticsTabKeys = (chartsAllowed: boolean): string[] =>
  chartsAllowed ? ["overview", "work-items"] : ["overview"];

/** Whether the menu lists Analytics: hidden only once both flags are known to be off. */
export const isAnalyticsEntryShown = (charts: boolean | undefined, taskReport: boolean | undefined): boolean =>
  !(charts === false && taskReport === false);
