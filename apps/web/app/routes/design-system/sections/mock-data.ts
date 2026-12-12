/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// Static fixtures for the Design System page. Property selects in @plane/blocks take async
// `getValues` fetchers; these fixtures back them so the page renders without a workspace or API.

import type { TPaginatedResponse } from "@plane/types";
import type { TIssuePriorities } from "@plane/types";

export const MOCK_STATES = [
  { id: "s-backlog", name: "Backlog", color: "#60646C", group: "backlog" as const, identifier: "DS" },
  { id: "s-todo", name: "Todo", color: "#3A3A3A", group: "unstarted" as const, identifier: "DS" },
  { id: "s-progress", name: "In progress", color: "#F59E0B", group: "started" as const, identifier: "DS" },
  { id: "s-done", name: "Done", color: "#16A34A", group: "completed" as const, identifier: "DS" },
  { id: "s-cancelled", name: "Cancelled", color: "#DC2626", group: "cancelled" as const, identifier: "DS" },
];

export const MOCK_MEMBERS = [
  { id: "m-ada", display_name: "Ada Lovelace" },
  { id: "m-grace", display_name: "Grace Hopper" },
  { id: "m-linus", display_name: "Linus Torvalds" },
  { id: "m-margaret", display_name: "Margaret Hamilton" },
];

export const MOCK_CYCLES = [
  { id: "c-1", name: "Sprint 12", status: "current" as const, identifier: "DS" },
  { id: "c-2", name: "Sprint 13", status: "upcoming" as const, identifier: "DS" },
  { id: "c-3", name: "Sprint 11", status: "completed" as const, identifier: "DS" },
];

export const MOCK_MODULES = [
  { id: "mod-1", name: "Design tokens", identifier: "DS" },
  { id: "mod-2", name: "Navigation", identifier: "DS" },
];

export const MOCK_PROJECTS = [
  { id: "p-ds", name: "Design System", identifier: "DS" },
  { id: "p-web", name: "Web", identifier: "WEB" },
];

export const MOCK_ESTIMATES = [
  { id: "e-1", displayValue: "1" },
  { id: "e-2", displayValue: "2" },
  { id: "e-3", displayValue: "3" },
  { id: "e-5", displayValue: "5" },
];

export const MOCK_LABELS = [
  { id: "l-ui", name: "UI", color: "#2563EB" },
  { id: "l-bug", name: "Bug", color: "#DC2626" },
  { id: "l-copy", name: "Copy", color: "#16A34A" },
];

export const MOCK_PRIORITIES: TIssuePriorities[] = ["urgent", "high", "medium", "low", "none"];

/** Serves a fixture list the way a paginated fetcher would, filtering by the search term. */
export function mockPage<T extends { name?: string; display_name?: string }>(
  items: T[],
  search?: string
): Promise<TPaginatedResponse<T[]>> {
  const query = (search ?? "").trim().toLowerCase();
  const results = query
    ? items.filter((item) => (item.name ?? item.display_name ?? "").toLowerCase().includes(query))
    : items;
  return Promise.resolve({ results });
}
