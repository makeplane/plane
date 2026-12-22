/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TUserProfile } from "@plane/types";
import { renderFormattedDate } from "@plane/utils";

/** The surface of each section of the page. */
export const CARD = "flex min-w-0 flex-col gap-3 rounded-lg border border-subtle bg-layer-1 p-4";

export const dayLabel = (date: string, system?: TUserProfile["calendar_system"]): string =>
  renderFormattedDate(date, "MMM dd", system) ?? date;

/** Whole percent, rounded half up; null when there is nothing to take a share of. */
export const percentOf = (part: number, total: number): number | null =>
  total > 0 ? Math.round((part * 100) / total) : null;

export const formatHours = (seconds: number): string =>
  `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m`;

export type TSortDirection = "asc" | "desc";

/** A sorted copy. Rows without a value come last in either direction. */
export const sortRows = <T>(rows: T[], value: (row: T) => number | string | null, direction: TSortDirection): T[] => {
  const sign = direction === "asc" ? 1 : -1;
  // a copy is sorted; the TS lib here has no toSorted
  // oxlint-disable-next-line unicorn/no-array-sort
  return [...rows].sort((left, right) => {
    const a = value(left);
    const b = value(right);
    if (a === null || b === null) return Number(a === null) - Number(b === null);
    if (typeof a === "string" || typeof b === "string") return sign * String(a).localeCompare(String(b));
    return sign * (a - b);
  });
};
