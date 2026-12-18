/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo, useState } from "react";
import { Logo } from "@plane/propel/emoji-icon-picker";
import { cn } from "@plane/utils";
import { formatRelative, todayString } from "./constants";
import {
  PROGRESS_STATUS_LABEL,
  PROGRESS_STATUS_ORDER,
  computeProgress,
  type TProgressStatus,
} from "./progress-math";
import type { TPortfolioTabProps } from "./types";

const STATUS_STYLE: Record<TProgressStatus, { dot: string; text: string }> = {
  overdue: { dot: "bg-danger-primary", text: "text-danger-primary" },
  behind: { dot: "bg-warning-primary", text: "text-warning-primary" },
  stalled: { dot: "bg-layer-3-active", text: "text-secondary" },
  ontrack: { dot: "bg-accent-primary", text: "text-accent-primary" },
  done: { dot: "bg-success-primary", text: "text-success-primary" },
};

export function PortfolioProgressTab({ portfolio, onOpenProject }: TPortfolioTabProps) {
  const [filter, setFilter] = useState<TProgressStatus | null>(null);

  const rows = useMemo(() => {
    const today = todayString();
    const now = Date.now();
    return (portfolio.projects ?? [])
      .map((p) => ({ p, ...computeProgress(p, today, now) }))
      .sort((a, b) => (a.gap === null ? 1 : b.gap === null ? -1 : a.gap - b.gap));
  }, [portfolio.projects]);

  const counts = PROGRESS_STATUS_ORDER.map((s) => ({ s, n: rows.filter((r) => r.status === s).length }));
  const shown = filter ? rows.filter((r) => r.status === filter) : rows;

  if (rows.length === 0) return <p className="p-5 text-13 text-tertiary">Danh mục chưa có dự án.</p>;

  return (
    <div className="flex flex-col gap-3 p-5">
      <p className="text-12 text-tertiary">
        Kỳ vọng là phần thời gian đã trôi qua giữa ngày bắt đầu và hạn. Chậm tiến độ: hoàn thành thấp hơn kỳ vọng hơn
        15 điểm. Đình trệ: dự án chưa đóng và không có hoạt động trong 14 ngày. Trễ hạn: quá hạn mà chưa hoàn thành.
      </p>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Lọc theo tình trạng">
        {counts.map(({ s, n }) => (
          <button
            key={s}
            type="button"
            aria-pressed={filter === s}
            onClick={() => setFilter(filter === s ? null : s)}
            className={cn(
              "flex items-center gap-1.5 rounded-full border px-3 py-1 text-12",
              filter === s ? "border-accent-strong bg-accent-subtle" : "border-subtle hover:bg-layer-transparent-hover",
              STATUS_STYLE[s].text
            )}
          >
            <span aria-hidden className={cn("size-2 rounded-full", STATUS_STYLE[s].dot)} />
            {PROGRESS_STATUS_LABEL[s]}: {n}
          </button>
        ))}
      </div>

      {shown.length === 0 && <p className="py-6 text-center text-13 text-tertiary">Không có dự án phù hợp.</p>}
      <ul className="flex flex-col gap-2">
        {shown.map(({ p, percent, expected, status }) => (
          <li key={p.id}>
            <button
              type="button"
              aria-label={`Mở dự án ${p.name}`}
              onClick={() => onOpenProject(p.id)}
              className="flex w-full flex-col gap-2 rounded-md border border-subtle p-3 text-left hover:bg-layer-transparent-hover"
            >
              <div className="flex flex-wrap items-center gap-2">
                <Logo logo={p.logo_props} size={16} />
                <span className="min-w-0 flex-1 truncate text-13 font-medium text-primary">{p.name}</span>
                <span className={cn("flex items-center gap-1.5 text-12", STATUS_STYLE[status].text)}>
                  <span aria-hidden className={cn("size-2 rounded-full", STATUS_STYLE[status].dot)} />
                  {PROGRESS_STATUS_LABEL[status]}
                </span>
              </div>
              <div className="relative h-2 w-full rounded-full bg-layer-2">
                <div
                  className="h-full rounded-full bg-success-primary"
                  style={{ width: `${Math.min(100, Math.max(0, percent))}%` }}
                />
                {expected !== null && (
                  <span
                    aria-hidden
                    title={`Kỳ vọng ${Math.round(expected)}%`}
                    className="absolute -top-1 -bottom-1 w-0.5 bg-accent-primary"
                    style={{ left: `${expected}%` }}
                  />
                )}
              </div>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-12 text-secondary">
                <span>
                  {percent}% · {p.progress.completed}/{p.progress.total - p.progress.cancelled} việc
                </span>
                <span>{expected !== null ? `Kỳ vọng ${Math.round(expected)}%` : "Kỳ vọng: chưa đủ ngày"}</span>
                <span>Hoạt động gần nhất: {formatRelative(p.last_activity_at)}</span>
                <span className={p.progress.overdue > 0 ? "text-danger-primary" : undefined}>
                  Việc trễ: {p.progress.overdue}
                </span>
              </div>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
