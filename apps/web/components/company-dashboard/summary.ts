/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TCompanyDashboard } from "./service";

type TWeek = TCompanyDashboard["trend"][number];

/**
 * The open work at the end of each week, counted back from the open count today: a week that
 * created more than it delivered had less open work before it. Ends on the open count.
 */
export const openSeries = (open: number, trend: TWeek[]): number[] => {
  const series: number[] = [];
  let level = open;
  for (let index = trend.length - 1; index >= 0; index--) {
    series[index] = level;
    level -= trend[index].created - trend[index].delivered;
  }
  return series;
};

/** Deliveries of the last week against the week before it; null with fewer than two weeks. */
export const weekOverWeek = (trend: TWeek[]): { direction: "up" | "down" | "flat"; count: number } | null => {
  if (trend.length < 2) return null;
  const difference = trend[trend.length - 1].delivered - trend[trend.length - 2].delivered;
  if (difference > 0) return { direction: "up", count: difference };
  if (difference < 0) return { direction: "down", count: -difference };
  return { direction: "flat", count: 0 };
};

/** Projects that have overdue work. */
export const atRiskCount = (projects: ReadonlyArray<{ overdue: number }>): number =>
  projects.filter((project) => project.overdue > 0).length;

/** The average progress of the projects, rounded; null without projects. */
export const averageProgress = (projects: ReadonlyArray<{ progress: number }>): number | null => {
  if (projects.length === 0) return null;
  return Math.round(projects.reduce((sum, project) => sum + project.progress, 0) / projects.length);
};

type TAgeBucket = "week" | "month" | "older";

/** The overdue work split by age, in age order, with shares rounded to whole percents. */
export const overdueMix = (
  age: Record<TAgeBucket, number>
): { total: number; parts: { key: TAgeBucket; count: number; percent: number }[] } => {
  const total = age.week + age.month + age.older;
  if (total === 0) return { total, parts: [] };
  const parts = (["week", "month", "older"] as const)
    .filter((key) => age[key] > 0)
    .map((key) => ({ key, count: age[key], percent: Math.round((age[key] * 100) / total) }));
  return { total, parts };
};
