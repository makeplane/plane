/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { format } from "date-fns";
import type {
  TPortfolioState,
  TProjectHealth,
  TProjectPlanningState,
  TProjectPriority,
} from "./types";

type TOption<T extends string> = { value: T; label: string; dot: string; text: string };

export const PORTFOLIO_STATE_OPTIONS: TOption<TPortfolioState>[] = [
  { value: "draft", label: "Nháp", dot: "bg-layer-3", text: "text-secondary" },
  { value: "planned", label: "Đã lên kế hoạch", dot: "bg-accent-primary", text: "text-accent-primary" },
  { value: "active", label: "Đang thực hiện", dot: "bg-warning-primary", text: "text-warning-primary" },
  { value: "completed", label: "Hoàn thành", dot: "bg-success-primary", text: "text-success-primary" },
  { value: "closed", label: "Đã đóng", dot: "bg-layer-3-active", text: "text-tertiary" },
];

export const PROJECT_STATE_OPTIONS: TOption<TProjectPlanningState>[] = [
  { value: "draft", label: "Nháp", dot: "bg-layer-3", text: "text-secondary" },
  { value: "planning", label: "Lập kế hoạch", dot: "bg-accent-primary", text: "text-accent-primary" },
  { value: "execution", label: "Thực hiện", dot: "bg-warning-primary", text: "text-warning-primary" },
  { value: "monitoring", label: "Giám sát", dot: "bg-success-subtle", text: "text-success-primary" },
  { value: "completed", label: "Hoàn thành", dot: "bg-success-primary", text: "text-success-primary" },
  { value: "cancelled", label: "Đã huỷ", dot: "bg-layer-3-active", text: "text-tertiary" },
];

export const PRIORITY_OPTIONS: TOption<TProjectPriority>[] = [
  { value: "urgent", label: "Khẩn cấp", dot: "bg-danger-primary", text: "text-danger-primary" },
  { value: "high", label: "Cao", dot: "bg-warning-primary", text: "text-warning-primary" },
  { value: "medium", label: "Trung bình", dot: "bg-accent-primary", text: "text-accent-primary" },
  { value: "low", label: "Thấp", dot: "bg-success-primary", text: "text-success-primary" },
  { value: "none", label: "Không", dot: "bg-layer-3", text: "text-tertiary" },
];

export const HEALTH_OPTIONS: TOption<TProjectHealth>[] = [
  { value: "on_track", label: "Đúng tiến độ", dot: "bg-success-primary", text: "text-success-primary" },
  { value: "at_risk", label: "Có rủi ro", dot: "bg-warning-primary", text: "text-warning-primary" },
  { value: "off_track", label: "Chệch hướng", dot: "bg-danger-primary", text: "text-danger-primary" },
];
export const HEALTH_NONE: Omit<TOption<TProjectHealth>, "value"> = {
  label: "Chưa cập nhật",
  dot: "bg-layer-3",
  text: "text-tertiary",
};

export const getHealthOption = (health: TProjectHealth | null | undefined) =>
  HEALTH_OPTIONS.find((o) => o.value === health) ?? HEALTH_NONE;

/** dd/MM/yyyy */
export const formatDate = (d: string | null | undefined): string => {
  if (!d) return "—";
  // "YYYY-MM-DD" is parsed as local time on purpose (new Date(str) would shift by timezone)
  const date = /^\d{4}-\d{2}-\d{2}$/.test(d) ? new Date(`${d}T00:00:00`) : new Date(d);
  return Number.isNaN(date.getTime()) ? "—" : format(date, "dd/MM/yyyy");
};

export const formatDateRange = (start: string | null, target: string | null) =>
  start || target ? `${formatDate(start)} – ${formatDate(target)}` : "Chưa đặt ngày";

/** Vietnamese relative time, e.g. "3 ngày trước". */
export const formatRelative = (d: string | null | undefined): string => {
  if (!d) return "—";
  const diff = Date.now() - new Date(d).getTime();
  if (Number.isNaN(diff)) return "—";
  const min = Math.floor(diff / 60000);
  if (min < 1) return "Vừa xong";
  if (min < 60) return `${min} phút trước`;
  const hours = Math.floor(min / 60);
  if (hours < 24) return `${hours} giờ trước`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days} ngày trước`;
  const months = Math.floor(days / 30);
  if (months < 12) return `${months} tháng trước`;
  return `${Math.floor(months / 12)} năm trước`;
};

/** Today as "YYYY-MM-DD" in local time, comparable to API date strings. */
export const todayString = (): string => format(new Date(), "yyyy-MM-dd");

export const projectIssuesHref = (slug: string, projectId: string) => `/${slug}/projects/${projectId}/issues/`;

/** Plane module statuses (modules with a target date are shown as milestones). */
export const MODULE_STATUS_LABEL: Record<string, string> = {
  backlog: "Backlog",
  planned: "Đã lên kế hoạch",
  "in-progress": "Đang làm",
  paused: "Tạm dừng",
  completed: "Hoàn thành",
  cancelled: "Đã huỷ",
};
