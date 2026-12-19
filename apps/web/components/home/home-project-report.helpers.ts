/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TModuleLevel, TModuleReportRow } from "./home-project-report.service";

/** The module levels in the order the report shows them. */
export const MODULE_LEVELS: TModuleLevel[] = ["epic", "story", "feature"];

/** Groups the modules by level, keeping the order the server sent them in. Every level is present. */
export const groupModulesByLevel = (modules: TModuleReportRow[]): Record<TModuleLevel, TModuleReportRow[]> => {
  const groups: Record<TModuleLevel, TModuleReportRow[]> = { epic: [], story: [], feature: [] };
  for (const module of modules) {
    if (groups[module.level]) groups[module.level].push(module);
  }
  return groups;
};

/** Translation key suffix of a module status: the server sends "in-progress", the locales use "in_progress". */
export const moduleStatusKey = (status: string): string => status.replace(/-/g, "_");

/** Clamps a progress value to a whole percent between 0 and 100 for the bar width. */
export const clampPercent = (value: number): number => Math.min(100, Math.max(0, Math.round(value)));

export type TProgressTone = "danger" | "warning" | "info" | "success";

/** Colour of a progress figure: red when far behind, amber when partly done, blue on the way, green when done. */
export const progressTone = (percent: number): TProgressTone => {
  const value = clampPercent(percent);
  if (value >= 100) return "success";
  if (value >= 66) return "info";
  if (value >= 33) return "warning";
  return "danger";
};

/** Token classes for a tone: the bar fill and the soft background of a widget. */
export const TONE_CLASSES: Record<TProgressTone, { fill: string; soft: string; text: string }> = {
  danger: { fill: "bg-danger-primary", soft: "bg-danger-subtle", text: "text-danger-primary" },
  warning: { fill: "bg-warning-primary", soft: "bg-warning-subtle", text: "text-warning-primary" },
  info: { fill: "bg-info-primary", soft: "bg-info-subtle", text: "text-info-primary" },
  success: { fill: "bg-success-primary", soft: "bg-success-subtle", text: "text-success-primary" },
};

/** Chart colours of the module statuses, in the order the server sends them. */
export const STATUS_CHART_COLORS: Record<string, string> = {
  backlog: "#9ca3af",
  planned: "#6366f1",
  "in-progress": "#f59e0b",
  paused: "#f97316",
  completed: "#22c55e",
  cancelled: "#ef4444",
};

/** Chart colours of the module levels. */
export const LEVEL_CHART_COLORS: Record<TModuleLevel, string> = {
  epic: "#a855f7",
  story: "#3b82f6",
  feature: "#14b8a6",
};

/** Chart colours of the work item state groups. */
export const STATE_GROUP_CHART_COLORS: Record<string, string> = {
  backlog: "#9ca3af",
  unstarted: "#6366f1",
  started: "#f59e0b",
  completed: "#22c55e",
  cancelled: "#ef4444",
};

/** Chart colours of the work item priorities. */
export const PRIORITY_CHART_COLORS: Record<string, string> = {
  urgent: "#ef4444",
  high: "#f97316",
  medium: "#f59e0b",
  low: "#3b82f6",
  none: "#9ca3af",
};

export type TDonutArc = { key: string; count: number; color: string; dash: number; offset: number };

/**
 * Arcs of a donut chart drawn with stroke-dasharray. Each arc is a dash length on a circle of the
 * given circumference, and its offset is the sum of the arcs before it. Zero counts are left out.
 */
export const donutArcs = (
  counts: Record<string, number>,
  colors: Record<string, string>,
  circumference: number
): TDonutArc[] => {
  const total = Object.values(counts).reduce((sum, count) => sum + count, 0);
  if (total <= 0) return [];
  let consumed = 0;
  const arcs: TDonutArc[] = [];
  for (const [key, count] of Object.entries(counts)) {
    if (count <= 0) continue;
    const dash = (count / total) * circumference;
    arcs.push({ key, count, color: colors[key] ?? "#9ca3af", dash, offset: consumed === 0 ? 0 : -consumed });
    consumed += dash;
  }
  return arcs;
};
