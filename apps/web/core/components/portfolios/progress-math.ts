/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// Pure progress rules for the portfolio progress tab. No React, no imports: runnable by `node --test`.
import type { TPortfolioProject } from "./types";

export type TProgressStatus = "done" | "overdue" | "behind" | "stalled" | "ontrack";
export const PROGRESS_STATUS_LABEL: Record<TProgressStatus, string> = {
  done: "Hoàn thành",
  overdue: "Trễ hạn",
  behind: "Chậm tiến độ",
  stalled: "Đình trệ",
  ontrack: "Đúng nhịp",
};
export const PROGRESS_STATUS_ORDER: TProgressStatus[] = ["overdue", "behind", "stalled", "ontrack", "done"];

const dayNum = (s: string) => {
  const [y, m, d] = s.split("-").map(Number);
  return Math.round(Date.UTC(y, m - 1, d) / 86400000);
};

/** Share of the planned period already elapsed, 0-100, or null without usable dates. */
export const expectedPercent = (start: string | null, target: string | null, today: string): number | null => {
  if (!start || !target) return null;
  const s = dayNum(start);
  const t = dayNum(target);
  const n = dayNum(today);
  if (s > n || t < s) return null;
  return Math.min(1, Math.max(0, (n - s + 1) / (t - s + 1))) * 100;
};

const STALL_MS = 14 * 86400000;

export const computeProgress = (
  p: Pick<TPortfolioProject, "planning" | "progress" | "is_overdue" | "last_activity_at">,
  today: string,
  nowMs: number
) => {
  const percent = p.progress.percent;
  const expected = expectedPercent(p.planning.start_date, p.planning.target_date, today);
  const state = p.planning.state;
  const open = state !== "completed" && state !== "cancelled";
  const last = p.last_activity_at ? new Date(p.last_activity_at).getTime() : NaN;
  let status: TProgressStatus = "ontrack";
  if (state === "completed" || percent === 100) status = "done";
  else if (p.is_overdue) status = "overdue";
  else if (expected !== null && percent < expected - 15) status = "behind";
  else if (open && (Number.isNaN(last) || nowMs - last > STALL_MS)) status = "stalled";
  return { percent, expected, status, gap: expected === null ? null : percent - expected };
};
