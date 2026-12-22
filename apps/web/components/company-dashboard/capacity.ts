/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TCompanyCostTrend } from "./service";

export type TLoadBand = "low" | "ok" | "high" | "over";

/** How a share of capacity reads: under half is idle, up to the whole is on track, over it is a strain. */
export const loadBand = (percent: number | null): TLoadBand | null => {
  if (percent === null) return null;
  if (percent < 50) return "low";
  if (percent <= 100) return "ok";
  if (percent <= 120) return "high";
  return "over";
};

/** An amount in its own currency; a dash for an amount that is not known. */
export const formatMoney = (amount: number | null, currency: string): string => {
  if (amount === null) return "—";
  return new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 2 }).format(amount);
};

export type TCostTrendRow = { start: string; end: string; amounts: Record<string, number | null> };

/** One row per week, with the amount of each currency in it, in the order the weeks came. */
export const costTrendRows = (trend: TCompanyCostTrend[]): TCostTrendRow[] => {
  const rows = new Map<string, TCostTrendRow>();
  for (const point of trend) {
    const row = rows.get(point.start) ?? { start: point.start, end: point.end, amounts: {} };
    row.amounts[point.currency] = point.actual;
    rows.set(point.start, row);
  }
  return [...rows.values()];
};
