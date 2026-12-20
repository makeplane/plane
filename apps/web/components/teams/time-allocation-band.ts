/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type TTimeAllocationBand = "brown" | "blue" | "green" | "yellow" | "red";

/**
 * The colour of a member's total planned time.
 * 0-20 brown, above 20 up to 60 blue, above 60 up to 80 green, above 80 up to 100 yellow, above 100 red.
 * The upper bound of each band is inclusive, so exactly 20 is brown and exactly 100 is yellow.
 */
export const getTimeAllocationBand = (total: number): TTimeAllocationBand => {
  if (total <= 20) return "brown";
  if (total <= 60) return "blue";
  if (total <= 80) return "green";
  if (total <= 100) return "yellow";
  return "red";
};

/** Chip colours per band: a soft background with a text colour that stays readable on it. */
export const TIME_ALLOCATION_BAND_STYLE: Record<TTimeAllocationBand, { background: string; color: string }> = {
  brown: { background: "#EADBC8", color: "#6B4423" },
  blue: { background: "#DBEAFE", color: "#1E40AF" },
  green: { background: "#DCFCE7", color: "#166534" },
  yellow: { background: "#FEF9C3", color: "#854D0E" },
  red: { background: "#FEE2E2", color: "#991B1B" },
};
