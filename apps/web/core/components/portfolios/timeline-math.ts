/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// Pure date math for the portfolio timeline. No React, no imports: runnable by `node --test`.
// A "day" is a number of calendar days since 1970-01-01 (UTC arithmetic, so no timezone / DST shift).

export type TZoom = "week" | "month" | "quarter";
export type TZoomConfig = { label: string; daysPerCol: number; colWidth: number };
export const ZOOMS: Record<TZoom, TZoomConfig> = {
  week: { label: "Tuần", daysPerCol: 1, colWidth: 32 },
  month: { label: "Tháng", daysPerCol: 1, colWidth: 10 },
  quarter: { label: "Quý", daysPerCol: 7, colWidth: 18 },
};
export const pxPerDay = (zoom: TZoom) => ZOOMS[zoom].colWidth / ZOOMS[zoom].daysPerCol;

type TProjectDates = {
  planning: { start_date: string | null; target_date: string | null };
  milestones?: { target_date: string | null }[];
};
export type TRange = { start: number; end: number; days: number };
export type TGeometry = { kind: "bar" | "open" | "marker" | "none"; left: number; width: number };

/** "YYYY-MM-DD" -> day number; parsed by hand, never through `new Date(str)`. */
export const parseDay = (s: string): number => {
  const [y, m, d] = s.split("-").map(Number);
  return Math.round(Date.UTC(y, m - 1, d) / 86400000);
};

const toDate = (day: number) => new Date(day * 86400000);

/** min(dates, today) - 7 days .. max(dates, today) + 14 days. */
export const buildRange = (projects: TProjectDates[], today: string): TRange => {
  const t = parseDay(today);
  let min = t;
  let max = t;
  const see = (s: string | null | undefined) => {
    if (!s) return;
    const n = parseDay(s);
    if (n < min) min = n;
    if (n > max) max = n;
  };
  for (const p of projects) {
    see(p.planning.start_date);
    see(p.planning.target_date);
    p.milestones?.forEach((m) => see(m.target_date));
  }
  const start = min - 7;
  const end = max + 14;
  return { start, end, days: end - start + 1 };
};

export const dayIndex = (range: TRange, date: string): number => parseDay(date) - range.start;

export const barGeometry = (project: TProjectDates, range: TRange, zoom: TZoom, today: string): TGeometry => {
  const ppd = pxPerDay(zoom);
  const { start_date: s, target_date: t } = project.planning;
  if (s && t) {
    const i = dayIndex(range, s);
    const j = dayIndex(range, t);
    return { kind: "bar", left: i * ppd, width: Math.max(1, j - i + 1) * ppd };
  }
  if (t) return { kind: "marker", left: dayIndex(range, t) * ppd, width: ppd };
  if (s) {
    const i = dayIndex(range, s);
    return { kind: "open", left: i * ppd, width: Math.max(1, dayIndex(range, today) - i + 1) * ppd };
  }
  return { kind: "none", left: 0, width: 0 };
};

/** A project is only past due the day AFTER its target date. */
export const isPastDue = (target: string | null, today: string): boolean => !!target && parseDay(target) < parseDay(today);

/** Month header segments covering the whole range. */
export const monthSegments = (range: TRange, zoom: TZoom): { label: string; left: number; width: number }[] => {
  const ppd = pxPerDay(zoom);
  const out: { label: string; left: number; width: number }[] = [];
  let i = 0;
  while (i < range.days) {
    const d = toDate(range.start + i);
    const next = Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1) / 86400000;
    const len = Math.min(range.days - i, next - (range.start + i));
    out.push({ label: `Tháng ${d.getUTCMonth() + 1}/${d.getUTCFullYear()}`, left: i * ppd, width: len * ppd });
    i += len;
  }
  return out;
};

/** Day-of-month for each day in the range (used by the "Tuần" zoom header). */
export const dayOfMonth = (range: TRange, i: number): number => toDate(range.start + i).getUTCDate();
