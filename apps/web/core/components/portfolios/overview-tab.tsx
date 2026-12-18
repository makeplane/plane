/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo } from "react";
import { addDays, format } from "date-fns";
import { cn } from "@plane/utils";
import { HealthBadge } from "./badges";
import {
  HEALTH_NONE,
  HEALTH_OPTIONS,
  PROJECT_STATE_OPTIONS,
  formatDate,
  formatRelative,
  todayString,
} from "./constants";
import type { TPortfolioTabProps } from "./types";

function StatCard({ label, value, tone }: { label: string; value: string | number; tone?: string }) {
  return (
    <div className="rounded-md border border-subtle bg-surface-1 p-3">
      <div className="text-11 text-tertiary">{label}</div>
      <div className={cn("mt-1 text-20 font-semibold text-primary", tone)}>{value}</div>
    </div>
  );
}

type TSegment = { key: string; label: string; count: number; dot: string };

function DistributionBar({ title, segments }: { title: string; segments: TSegment[] }) {
  const total = segments.reduce((sum, s) => sum + s.count, 0);
  return (
    <section className="rounded-md border border-subtle bg-surface-1 p-4">
      <h3 className="mb-3 text-13 font-medium text-primary">{title}</h3>
      <div className="flex h-3 w-full overflow-hidden rounded-full bg-layer-2" role="img" aria-label={title}>
        {total > 0 &&
          segments
            .filter((s) => s.count > 0)
            .map((s) => (
              <div key={s.key} className={s.dot} style={{ width: `${(s.count / total) * 100}%` }} title={s.label} />
            ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1">
        {segments.map((s) => (
          <li key={s.key} className="flex items-center gap-1.5 text-12 text-secondary">
            <span aria-hidden className={cn("size-2 rounded-full", s.dot)} />
            {s.label}: {s.count}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-md border border-subtle bg-surface-1 p-4">
      <h3 className="mb-3 text-13 font-medium text-primary">{title}</h3>
      {children}
    </section>
  );
}

function ProjectLink({ id, name, onOpen }: { id: string; name: string; onOpen: (id: string) => void }) {
  return (
    <button type="button" onClick={() => onOpen(id)} className="truncate text-left text-13 text-primary hover:underline">
      {name}
    </button>
  );
}

export function PortfolioOverviewTab({ portfolio, onOpenProject }: TPortfolioTabProps) {
  const { summary } = portfolio;
  const projects = portfolio.projects ?? [];

  const { milestones, updates, dueSoon } = useMemo(() => {
    const today = todayString();
    const limit = format(addDays(new Date(), 30), "yyyy-MM-dd");
    const all = projects.flatMap((p) =>
      p.milestones.filter((m) => m.target_date).map((m) => ({ m, project: p }))
    );
    const byDate = (a: { m: { target_date: string | null } }, b: { m: { target_date: string | null } }) =>
      (a.m.target_date ?? "").localeCompare(b.m.target_date ?? "");
    const overdue = all.filter((x) => (x.m.target_date as string) < today && x.m.percent < 100).sort(byDate);
    const upcoming = all
      .filter((x) => (x.m.target_date as string) >= today)
      .sort(byDate)
      .slice(0, 8);
    return {
      milestones: [...overdue.map((x) => ({ ...x, late: true })), ...upcoming.map((x) => ({ ...x, late: false }))],
      updates: projects
        .filter((p) => p.latest_update)
        .sort((a, b) => (b.latest_update?.created_at ?? "").localeCompare(a.latest_update?.created_at ?? ""))
        .slice(0, 6),
      // finished / cancelled projects are not "due soon"
      dueSoon: projects
        .filter(
          (p) =>
            p.planning.target_date &&
            p.planning.target_date <= limit &&
            p.planning.state !== "completed" &&
            p.planning.state !== "cancelled"
        )
        .sort((a, b) => (a.planning.target_date as string).localeCompare(b.planning.target_date as string)),
    };
  }, [projects]);

  return (
    <div className="space-y-4 p-5">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
        <StatCard label="Tổng dự án" value={summary.total_projects} />
        <StatCard label="Hoàn thành" value={summary.completed_projects} />
        <StatCard label="Đang thực hiện" value={summary.in_progress_projects} />
        <StatCard label="Có rủi ro" value={summary.at_risk_projects} />
        <StatCard label="Trễ hạn" value={summary.overdue_projects} tone={summary.overdue_projects ? "text-danger-primary" : ""} />
        <StatCard label="Tiến độ chung" value={`${summary.percent}%`} />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <DistributionBar
          title="Phân bổ trạng thái"
          segments={PROJECT_STATE_OPTIONS.map((o) => ({
            key: o.value,
            label: o.label,
            count: summary.state_distribution?.[o.value] ?? 0,
            dot: o.dot,
          }))}
        />
        <DistributionBar
          title="Sức khoẻ dự án"
          segments={[
            ...HEALTH_OPTIONS.map((o) => ({
              key: o.value,
              label: o.label,
              count: summary.health_distribution?.[o.value] ?? 0,
              dot: o.dot,
            })),
            { key: "none", label: HEALTH_NONE.label, count: summary.health_distribution?.none ?? 0, dot: HEALTH_NONE.dot },
          ]}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Section title="Mốc sắp tới">
          {milestones.length === 0 ? (
            <p className="text-13 text-tertiary">Chưa có mốc nào.</p>
          ) : (
            <ul className="space-y-2">
              {milestones.map(({ m, project, late }) => (
                <li key={m.id} className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-12">
                  <span className={cn("min-w-0 flex-1 truncate text-13", late ? "text-danger-primary" : "text-primary")}>
                    {late && <strong>Trễ · </strong>}
                    {m.name}
                  </span>
                  <ProjectLink id={project.id} name={project.name} onOpen={onOpenProject} />
                  <span className={late ? "text-danger-primary" : "text-secondary"}>{formatDate(m.target_date)}</span>
                  <span className="w-9 text-right text-secondary">{m.percent}%</span>
                </li>
              ))}
            </ul>
          )}
        </Section>

        <Section title="Sắp đến hạn">
          {dueSoon.length === 0 ? (
            <p className="text-13 text-tertiary">Không có dự án nào sắp đến hạn.</p>
          ) : (
            <ul className="space-y-2">
              {dueSoon.map((p) => (
                <li key={p.id} className="flex items-center gap-3">
                  <div className="min-w-0 flex-1">
                    <ProjectLink id={p.id} name={p.name} onOpen={onOpenProject} />
                  </div>
                  <span className={cn("text-12", p.is_overdue ? "text-danger-primary" : "text-secondary")}>
                    {p.is_overdue && <strong>Trễ hạn · </strong>}
                    {formatDate(p.planning.target_date)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>

      <Section title="Cập nhật gần đây">
        {updates.length === 0 ? (
          <p className="text-13 text-tertiary">Chưa có cập nhật nào.</p>
        ) : (
          <ul className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            {updates.map((p) => {
              const u = p.latest_update!;
              return (
                <li key={u.id} className="space-y-1 rounded-md border border-subtle p-3">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <HealthBadge health={u.health} />
                    <ProjectLink id={p.id} name={p.name} onOpen={onOpenProject} />
                  </div>
                  <div className="text-11 text-tertiary">
                    {u.created_by?.display_name ?? "—"} · {formatRelative(u.created_at)}
                  </div>
                  <p className="line-clamp-2 text-12 text-secondary">{u.description}</p>
                </li>
              );
            })}
          </ul>
        )}
      </Section>
    </div>
  );
}
