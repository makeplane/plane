/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { Logo } from "@plane/propel/emoji-icon-picker";
import { CustomSelect } from "@plane/ui";
import { cn } from "@plane/utils";
import { ProjectStateBadge } from "./badges";
import { formatDate, getHealthOption, todayString } from "./constants";
import {
  ZOOMS,
  barGeometry,
  buildRange,
  dayIndex,
  dayOfMonth,
  monthSegments,
  pxPerDay,
  type TZoom,
} from "./timeline-math";
import type { TPortfolioProject, TPortfolioTabProps } from "./types";

const ROW_H = 40;
const LEFT_COL = "w-[140px] md:w-[220px]";

export function PortfolioTimelineTab({ portfolio, onOpenProject }: TPortfolioTabProps) {
  const [zoom, setZoom] = useState<TZoom>("month");
  const scrollRef = useRef<HTMLDivElement>(null);
  const today = todayString();
  const projects = useMemo(() => portfolio.projects ?? [], [portfolio.projects]);
  const range = useMemo(() => buildRange(projects, today), [projects, today]);
  const ppd = pxPerDay(zoom);
  const plotWidth = range.days * ppd;
  const todayLeft = dayIndex(range, today) * ppd;
  const months = useMemo(() => monthSegments(range, zoom), [range, zoom]);

  const dated = projects.filter((p) => p.planning.start_date || p.planning.target_date);
  const undated = projects.filter((p) => !p.planning.start_date && !p.planning.target_date);

  // bring today into view on mount and whenever the scale changes
  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollLeft = Math.max(0, todayLeft - el.clientWidth / 3);
  }, [zoom, todayLeft]);

  if (projects.length === 0) return <p className="p-5 text-13 text-tertiary">Danh mục chưa có dự án.</p>;

  const gridLines = (
    <>
      {months.map((m) => (
        <span key={m.left} aria-hidden className="absolute inset-y-0 border-l border-subtle" style={{ left: m.left }} />
      ))}
      <span
        aria-hidden
        className="absolute inset-y-0 z-[1] w-px bg-danger-primary"
        style={{ left: todayLeft + ppd / 2 }}
      />
    </>
  );

  return (
    <div className="flex flex-col gap-3 p-5">
      <div className="flex items-center gap-2">
        <span className="text-13 text-secondary">Thang thời gian</span>
        <CustomSelect
          value={zoom}
          onChange={setZoom}
          label={<span className="text-13">{ZOOMS[zoom].label}</span>}
          input
        >
          {(Object.keys(ZOOMS) as TZoom[]).map((z) => (
            <CustomSelect.Option key={z} value={z}>
              {ZOOMS[z].label}
            </CustomSelect.Option>
          ))}
        </CustomSelect>
        <span className="flex items-center gap-1.5 text-12 text-danger-primary">
          <span aria-hidden className="h-3 w-px bg-danger-primary" />
          Hôm nay: {formatDate(today)}
        </span>
      </div>

      {dated.length > 0 && (
        <div ref={scrollRef} className="overflow-x-auto rounded-md border border-subtle">
          <div style={{ width: "max-content", minWidth: "100%" }}>
            {/* header */}
            <div className="flex border-b border-subtle bg-layer-1 text-12 text-secondary">
              <div className={cn("sticky left-0 z-10 shrink-0 bg-layer-1 px-3 py-2 font-medium", LEFT_COL)}>Dự án</div>
              <div className="relative shrink-0" style={{ width: plotWidth, height: zoom === "week" ? 44 : 28 }}>
                {months.map((m) => (
                  <span
                    key={m.left}
                    className="absolute top-0 truncate border-l border-subtle px-1.5 py-1"
                    style={{ left: m.left, width: m.width }}
                  >
                    {m.label}
                  </span>
                ))}
                {zoom === "week" &&
                  Array.from({ length: range.days }, (_, i) => (
                    <span
                      key={i}
                      aria-hidden
                      className="absolute bottom-0 text-center text-11 text-tertiary"
                      style={{ left: i * ppd, width: ppd }}
                    >
                      {dayOfMonth(range, i)}
                    </span>
                  ))}
              </div>
            </div>
            {dated.map((p) => (
              <TimelineRow
                key={p.id}
                project={p}
                zoom={zoom}
                range={range}
                today={today}
                plotWidth={plotWidth}
                gridLines={gridLines}
                onOpenProject={onOpenProject}
              />
            ))}
          </div>
        </div>
      )}

      {undated.length > 0 && (
        <div className="flex flex-col gap-2 rounded-md border border-subtle p-3">
          <h3 className="text-13 font-medium text-primary">Chưa có ngày ({undated.length})</h3>
          <p className="text-12 text-tertiary">Đặt ngày ở tab Dự án hoặc bảng bên phải</p>
          <ul className="flex flex-col gap-1">
            {undated.map((p) => (
              <li key={p.id}>
                <button
                  type="button"
                  aria-label={`Mở dự án ${p.name}`}
                  onClick={() => onOpenProject(p.id)}
                  className="flex w-full items-center gap-2 rounded-sm px-1 py-1 text-left hover:bg-layer-transparent-hover"
                >
                  <Logo logo={p.logo_props} size={16} />
                  <span className="truncate text-13 text-primary">{p.name}</span>
                  <ProjectStateBadge state={p.planning.state} />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

type TRowProps = {
  project: TPortfolioProject;
  zoom: TZoom;
  range: ReturnType<typeof buildRange>;
  today: string;
  plotWidth: number;
  gridLines: React.ReactNode;
  onOpenProject: (id: string) => void;
};

function TimelineRow({ project: p, zoom, range, today, plotWidth, gridLines, onOpenProject }: TRowProps) {
  const geo = barGeometry(p, range, zoom, today);
  const ppd = pxPerDay(zoom);
  const health = getHealthOption(p.health);
  const percent = Math.min(100, Math.max(0, p.progress.percent));
  const danger = p.is_overdue;
  const label = `${p.name}: ${formatDate(p.planning.start_date)} – ${formatDate(p.planning.target_date)}, ${percent}%${danger ? ", trễ hạn" : ""}`;

  return (
    <div className="flex border-b border-subtle last:border-b-0" style={{ height: ROW_H }}>
      <div className={cn("sticky left-0 z-10 flex shrink-0 items-center gap-1.5 bg-surface-1 px-3", LEFT_COL)}>
        <span
          role="img"
          aria-label={`Sức khoẻ: ${health.label}`}
          title={health.label}
          className={cn("size-2 flex-shrink-0 rounded-full", health.dot)}
        />
        <Logo logo={p.logo_props} size={14} />
        <div className="min-w-0 flex-1">
          <button
            type="button"
            aria-label={`Mở dự án ${p.name}`}
            onClick={() => onOpenProject(p.id)}
            className="block w-full truncate text-left text-12 font-medium text-primary hover:underline"
          >
            {p.name}
          </button>
          <div className="flex items-center gap-1.5 truncate">
            <span className="hidden md:inline">
              <ProjectStateBadge state={p.planning.state} />
            </span>
            {danger && <span className="text-11 font-medium text-danger-primary">Trễ hạn</span>}
          </div>
        </div>
      </div>
      <div className="relative shrink-0" style={{ width: plotWidth }}>
        {gridLines}
        {geo.kind === "bar" || geo.kind === "open" ? (
          <button
            type="button"
            aria-label={label}
            title={label}
            onClick={() => onOpenProject(p.id)}
            className={cn(
              "absolute top-2.5 h-5 overflow-hidden rounded-sm text-left",
              danger ? "bg-danger-subtle" : "bg-accent-subtle",
              geo.kind === "open" && "border border-dashed border-strong"
            )}
            style={{ left: geo.left, width: geo.width }}
          >
            <span
              aria-hidden
              className={cn("absolute inset-y-0 left-0", danger ? "bg-danger-primary" : "bg-accent-primary")}
              style={{ width: `${percent}%` }}
            />
            {geo.width >= 44 && (
              <span className="relative px-1.5 text-11 leading-5 font-medium text-primary">{percent}%</span>
            )}
          </button>
        ) : (
          <button
            type="button"
            aria-label={`Hạn ${p.name}: ${formatDate(p.planning.target_date)}`}
            title={`Hạn: ${formatDate(p.planning.target_date)}`}
            onClick={() => onOpenProject(p.id)}
            className={cn(
              "absolute top-3 size-4 rotate-45 rounded-[2px]",
              danger ? "bg-danger-primary" : "bg-accent-primary"
            )}
            style={{ left: geo.left + ppd / 2 - 8 }}
          />
        )}
        {p.milestones
          .filter((m) => m.target_date)
          .map((m) => {
            const t = `${m.name} · ${formatDate(m.target_date)} · ${m.percent}%`;
            return (
              <span
                key={m.id}
                role="img"
                aria-label={`Mốc ${t}`}
                title={t}
                className="absolute top-[26px] z-[2] size-2.5 rotate-45 border border-surface-1 bg-warning-primary"
                style={{ left: dayIndex(range, m.target_date as string) * ppd + ppd / 2 - 5 }}
              />
            );
          })}
      </div>
    </div>
  );
}
