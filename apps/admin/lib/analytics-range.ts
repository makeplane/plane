/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TBillingAnalyticsParams, TBillingRevenueRange } from "@plane/types";

/** What the revenue chart shows: one of the fixed ranges, or the days picked on the calendar. */
export type TRevenueSelection = { range: TBillingRevenueRange } | { from: Date; to: Date };

const pad = (value: number) => String(value).padStart(2, "0");

/** The day as the viewer's calendar shows it; `toISOString` would move it east of Greenwich. */
const isoDay = (date: Date) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;

export const analyticsParams = (selection: TRevenueSelection): TBillingAnalyticsParams =>
  "range" in selection ? { range: selection.range } : { from: isoDay(selection.from), to: isoDay(selection.to) };
