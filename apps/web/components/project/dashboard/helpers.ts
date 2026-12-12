/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TPriorityKey, TStateGroupKey } from "./service";

export const projectDashboardUrl = (workspaceSlug: string, projectId: string): string =>
  `/${workspaceSlug}/projects/${projectId}/dashboard`;

/** State groups in the order of the work flow. */
export const STATE_GROUPS: TStateGroupKey[] = ["backlog", "unstarted", "started", "completed", "cancelled"];

/** Neighbouring colours stay apart for colour-blind readers; backlog is grey on purpose. */
export const STATE_CHART_COLORS: Record<TStateGroupKey, string> = {
  backlog: "#9ca3af",
  unstarted: "#6366f1",
  started: "#f59e0b",
  completed: "#059669",
  cancelled: "#ef4444",
};

export const PRIORITIES: TPriorityKey[] = ["urgent", "high", "medium", "low", "none"];

export const PRIORITY_CHART_COLORS: Record<TPriorityKey, string> = {
  urgent: "#ef4444",
  high: "#f97316",
  medium: "#eab308",
  low: "#3b82f6",
  none: "#9ca3af",
};

type TProjectNameClickInput = {
  /** undefined while the workspace's flags load. */
  dashboardAllowed: boolean | undefined;
  isAccordionMode: boolean;
  isListOpen: boolean;
  dashboardUrl: string;
  defaultTabUrl: string;
};

/**
 * What a click on a project's name in the sidebar does. With the dashboard it opens that page and keeps the
 * submenu open; without it, accordion mode toggles the submenu and tabbed mode opens the default tab.
 */
export const projectNameClick = (input: TProjectNameClickInput) => {
  const { dashboardAllowed, isAccordionMode, isListOpen, dashboardUrl, defaultTabUrl } = input;
  if (dashboardAllowed)
    return { href: dashboardUrl, navigateTo: dashboardUrl, listOpen: isAccordionMode ? true : isListOpen };
  return {
    href: defaultTabUrl,
    navigateTo: isAccordionMode ? null : defaultTabUrl,
    listOpen: isAccordionMode ? !isListOpen : isListOpen,
  };
};
