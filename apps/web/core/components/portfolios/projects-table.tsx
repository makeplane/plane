/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { Logo } from "@plane/propel/emoji-icon-picker";
import { SearchIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { AlertModalCore, CustomMenu, CustomSelect } from "@plane/ui";
import { cn, renderFormattedPayloadDate } from "@plane/utils";
// components
import { DateDropdown } from "@/components/dropdowns/date";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import { portfolioService } from "@/services/bih-portfolio.service";
// local imports
import { HealthBadge, PriorityBadge, ProjectStateBadge } from "./badges";
import {
  HEALTH_OPTIONS,
  PRIORITY_OPTIONS,
  PROJECT_STATE_OPTIONS,
  formatDate,
  formatRelative,
} from "./constants";
import type {
  TPortfolioProject,
  TPortfolioTabProps,
  TProjectHealth,
  TProjectPlanningPayload,
  TProjectPlanningState,
  TProjectPriority,
} from "./types";
import { mutatePortfolios } from "./use-portfolios";

type TSortKey =
  | "name"
  | "state"
  | "health"
  | "priority"
  | "lead"
  | "start"
  | "target"
  | "progress"
  | "overdue"
  | "activity";
type TSortState = { key: TSortKey; dir: "asc" | "desc" };

const COLUMNS: { key: TSortKey; label: string }[] = [
  { key: "name", label: "Dự án" },
  { key: "state", label: "Trạng thái" },
  { key: "health", label: "Sức khoẻ" },
  { key: "priority", label: "Ưu tiên" },
  { key: "lead", label: "Phụ trách" },
  { key: "start", label: "Bắt đầu" },
  { key: "target", label: "Hạn" },
  { key: "progress", label: "Tiến độ" },
  { key: "overdue", label: "Việc trễ" },
  { key: "activity", label: "Hoạt động" },
];

const indexOf = (opts: { value: string }[], v: string | null) => {
  const i = opts.findIndex((o) => o.value === v);
  return i === -1 ? 99 : i;
};

const sortValue = (p: TPortfolioProject, key: TSortKey): string | number => {
  switch (key) {
    case "name":
      return p.name.toLowerCase();
    case "state":
      return indexOf(PROJECT_STATE_OPTIONS, p.planning.state);
    case "health":
      return indexOf(HEALTH_OPTIONS, p.health);
    case "priority":
      return indexOf(PRIORITY_OPTIONS, p.planning.priority);
    case "lead":
      return p.project_lead?.display_name.toLowerCase() ?? "";
    case "start":
      return p.planning.start_date ?? "";
    case "target":
      return p.planning.target_date ?? "";
    case "progress":
      return p.progress.percent;
    case "overdue":
      return p.progress.overdue;
    case "activity":
      return p.last_activity_at ?? "";
  }
};

type Props = TPortfolioTabProps & { onAddProjects: () => void };

export const PortfolioProjectsTable = observer(function PortfolioProjectsTable(props: Props) {
  const { portfolio, onOpenProject, onAddProjects } = props;
  const slug = useParams().workspaceSlug?.toString() ?? "";
  const { allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const [query, setQuery] = useState("");
  const [stateFilter, setStateFilter] = useState<TProjectPlanningState | "all">("all");
  const [healthFilter, setHealthFilter] = useState<TProjectHealth | "none" | "all">("all");
  const [priorityFilter, setPriorityFilter] = useState<TProjectPriority | "all">("all");
  const [onlyOverdue, setOnlyOverdue] = useState(false);
  const [sort, setSort] = useState<TSortState>({ key: "name", dir: "asc" });
  const [removing, setRemoving] = useState<TPortfolioProject | undefined>();
  const [isRemoving, setIsRemoving] = useState(false);

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    const filtered = (portfolio.projects ?? []).filter(
      (p) =>
        (!q || `${p.name} ${p.identifier}`.toLowerCase().includes(q)) &&
        (stateFilter === "all" || p.planning.state === stateFilter) &&
        (healthFilter === "all" || (p.health ?? "none") === healthFilter) &&
        (priorityFilter === "all" || p.planning.priority === priorityFilter) &&
        (!onlyOverdue || p.is_overdue)
    );
    const sign = sort.dir === "asc" ? 1 : -1;
    return filtered.sort((a, b) => {
      const x = sortValue(a, sort.key);
      const y = sortValue(b, sort.key);
      // empty dates / text always sink to the bottom regardless of direction
      if (x === "" && y !== "") return 1;
      if (y === "" && x !== "") return -1;
      return (x < y ? -1 : x > y ? 1 : 0) * sign;
    });
  }, [portfolio.projects, query, stateFilter, healthFilter, priorityFilter, onlyOverdue, sort]);

  const toggleSort = (key: TSortKey) =>
    setSort((s) => (s.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: "asc" }));

  const updatePlanning = async (p: TPortfolioProject, data: TProjectPlanningPayload) => {
    try {
      await portfolioService.updatePlanning(slug, p.id, data);
      await mutatePortfolios(slug, { portfolioId: portfolio.id, projectId: p.id });
    } catch (err: any) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Lỗi", message: err?.error ?? "Không thể cập nhật dự án." });
    }
  };

  const confirmRemove = async () => {
    if (!removing) return;
    setIsRemoving(true);
    try {
      await portfolioService.removeProject(slug, portfolio.id, removing.id);
      await mutatePortfolios(slug, { portfolioId: portfolio.id, projectId: removing.id });
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Thành công", message: "Đã gỡ dự án khỏi danh mục." });
      setRemoving(undefined);
    } catch (err: any) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Lỗi", message: err?.error ?? "Không thể gỡ dự án." });
    } finally {
      setIsRemoving(false);
    }
  };

  const canAdd = isAdmin && !portfolio.archived_at;

  if ((portfolio.projects ?? []).length === 0)
    return (
      <div className="flex flex-col items-center gap-3 p-10 text-center">
        <p className="text-14 text-primary">Danh mục chưa có dự án.</p>
        {canAdd && (
          <Button variant="primary" onClick={onAddProjects}>
            Thêm dự án
          </Button>
        )}
      </div>
    );

  return (
    <div className="flex flex-col gap-3 p-5">
      <AlertModalCore
        isOpen={!!removing}
        handleClose={() => setRemoving(undefined)}
        handleSubmit={confirmRemove}
        isSubmitting={isRemoving}
        title="Gỡ khỏi danh mục"
        content="Gỡ dự án khỏi danh mục? Dự án vẫn còn nguyên."
        primaryButtonText={{ loading: "Đang gỡ", default: "Gỡ" }}
        secondaryButtonText="Huỷ"
      />
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex h-8 min-w-48 flex-1 items-center gap-2 rounded-md border border-subtle px-2 md:max-w-xs">
          <SearchIcon className="text-secondary" width={14} height={14} strokeWidth={2} />
          <input
            aria-label="Tìm dự án"
            className="w-full bg-transparent text-13 text-secondary placeholder:text-placeholder focus:outline-none"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Tìm theo tên hoặc mã"
          />
        </div>
        <CustomSelect
          value={stateFilter}
          onChange={setStateFilter}
          label={
            <span className="text-13">
              {PROJECT_STATE_OPTIONS.find((o) => o.value === stateFilter)?.label ?? "Mọi trạng thái"}
            </span>
          }
          input
        >
          <CustomSelect.Option value="all">Mọi trạng thái</CustomSelect.Option>
          {PROJECT_STATE_OPTIONS.map((o) => (
            <CustomSelect.Option key={o.value} value={o.value}>
              {o.label}
            </CustomSelect.Option>
          ))}
        </CustomSelect>
        <CustomSelect
          value={healthFilter}
          onChange={setHealthFilter}
          label={
            <span className="text-13">
              {healthFilter === "all"
                ? "Mọi sức khoẻ"
                : healthFilter === "none"
                  ? "Chưa cập nhật"
                  : HEALTH_OPTIONS.find((o) => o.value === healthFilter)?.label}
            </span>
          }
          input
        >
          <CustomSelect.Option value="all">Mọi sức khoẻ</CustomSelect.Option>
          {HEALTH_OPTIONS.map((o) => (
            <CustomSelect.Option key={o.value} value={o.value}>
              {o.label}
            </CustomSelect.Option>
          ))}
          <CustomSelect.Option value="none">Chưa cập nhật</CustomSelect.Option>
        </CustomSelect>
        <CustomSelect
          value={priorityFilter}
          onChange={setPriorityFilter}
          label={
            <span className="text-13">
              {PRIORITY_OPTIONS.find((o) => o.value === priorityFilter)?.label ?? "Mọi mức ưu tiên"}
            </span>
          }
          input
        >
          <CustomSelect.Option value="all">Mọi mức ưu tiên</CustomSelect.Option>
          {PRIORITY_OPTIONS.map((o) => (
            <CustomSelect.Option key={o.value} value={o.value}>
              {o.label}
            </CustomSelect.Option>
          ))}
        </CustomSelect>
        <label className="flex items-center gap-2 text-13 text-secondary">
          <input type="checkbox" checked={onlyOverdue} onChange={(e) => setOnlyOverdue(e.target.checked)} />
          Chỉ dự án trễ hạn
        </label>
        {canAdd && (
          <Button variant="secondary" className="ml-auto" onClick={onAddProjects}>
            Thêm dự án
          </Button>
        )}
      </div>

      <div className="overflow-x-auto rounded-md border border-subtle">
        <table className="w-full min-w-[1100px] border-collapse text-left text-13">
          <thead className="bg-layer-1 text-12 text-secondary">
            <tr>
              {COLUMNS.map((c) => (
                <th
                  key={c.key}
                  scope="col"
                  aria-sort={sort.key === c.key ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}
                  className="px-3 py-2 font-medium"
                >
                  <button type="button" onClick={() => toggleSort(c.key)} className="flex items-center gap-1 hover:text-primary">
                    {c.label}
                    <span aria-hidden className="text-tertiary">
                      {sort.key === c.key ? (sort.dir === "asc" ? "↑" : "↓") : ""}
                    </span>
                  </button>
                </th>
              ))}
              {isAdmin && (
                <th scope="col" className="w-10 px-3 py-2">
                  <span className="sr-only">Thao tác</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={COLUMNS.length + 1} className="px-3 py-6 text-center text-tertiary">
                  Không có dự án phù hợp.
                </td>
              </tr>
            )}
            {rows.map((p) => {
              const editable = p.my_role === 20 && !p.archived_at;
              const stop = (e: React.SyntheticEvent) => e.stopPropagation();
              return (
                <tr
                  key={p.id}
                  onClick={() => onOpenProject(p.id)}
                  className="cursor-pointer border-t border-subtle hover:bg-layer-transparent-hover"
                >
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-2">
                      <Logo logo={p.logo_props} size={16} />
                      <button
                        type="button"
                        onClick={(e) => {
                          stop(e);
                          onOpenProject(p.id);
                        }}
                        className="max-w-56 truncate text-left font-medium text-primary hover:underline"
                      >
                        {p.name}
                      </button>
                      <span className="text-11 text-tertiary">{p.identifier}</span>
                    </div>
                  </td>
                  <td className="px-3 py-2" onClick={stop}>
                    {editable ? (
                      <CustomSelect
                        value={p.planning.state}
                        onChange={(v: TProjectPlanningState) => updatePlanning(p, { state: v })}
                        label={<ProjectStateBadge state={p.planning.state} />}
                        input
                      >
                        {PROJECT_STATE_OPTIONS.map((o) => (
                          <CustomSelect.Option key={o.value} value={o.value}>
                            <ProjectStateBadge state={o.value} />
                          </CustomSelect.Option>
                        ))}
                      </CustomSelect>
                    ) : (
                      <ProjectStateBadge state={p.planning.state} />
                    )}
                  </td>
                  <td className="px-3 py-2">
                    <HealthBadge health={p.health} />
                  </td>
                  <td className="px-3 py-2" onClick={stop}>
                    {editable ? (
                      <CustomSelect
                        value={p.planning.priority}
                        onChange={(v: TProjectPriority) => updatePlanning(p, { priority: v })}
                        label={<PriorityBadge priority={p.planning.priority} />}
                        input
                      >
                        {PRIORITY_OPTIONS.map((o) => (
                          <CustomSelect.Option key={o.value} value={o.value}>
                            <PriorityBadge priority={o.value} />
                          </CustomSelect.Option>
                        ))}
                      </CustomSelect>
                    ) : (
                      <PriorityBadge priority={p.planning.priority} />
                    )}
                  </td>
                  <td className="px-3 py-2 text-secondary">{p.project_lead?.display_name ?? "—"}</td>
                  <td className="px-3 py-2" onClick={stop}>
                    {editable ? (
                      <DateDropdown
                        value={p.planning.start_date}
                        onChange={(d) => updatePlanning(p, { start_date: d ? renderFormattedPayloadDate(d) : null })}
                        buttonVariant="transparent-with-text"
                        placeholder="Bắt đầu"
                        maxDate={p.planning.target_date ? new Date(`${p.planning.target_date}T00:00:00`) : undefined}
                      />
                    ) : (
                      <span className="text-secondary">{formatDate(p.planning.start_date)}</span>
                    )}
                  </td>
                  <td className="px-3 py-2" onClick={stop}>
                    <div className="flex items-center gap-2">
                      {editable ? (
                        <DateDropdown
                          value={p.planning.target_date}
                          onChange={(d) => updatePlanning(p, { target_date: d ? renderFormattedPayloadDate(d) : null })}
                          buttonVariant="transparent-with-text"
                          placeholder="Hạn"
                          minDate={p.planning.start_date ? new Date(`${p.planning.start_date}T00:00:00`) : undefined}
                        />
                      ) : (
                        <span className="text-secondary">{formatDate(p.planning.target_date)}</span>
                      )}
                      {p.is_overdue && <span className="text-11 font-medium text-danger-primary">Trễ hạn</span>}
                    </div>
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-2">
                      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-layer-2">
                        <div
                          className="h-full bg-success-primary"
                          style={{ width: `${Math.min(100, Math.max(0, p.progress.percent))}%` }}
                        />
                      </div>
                      <span className="w-9 text-12 text-secondary">{p.progress.percent}%</span>
                    </div>
                  </td>
                  <td className={cn("px-3 py-2", p.progress.overdue > 0 ? "text-danger-primary" : "text-secondary")}>
                    {p.progress.overdue}
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap text-secondary">{formatRelative(p.last_activity_at)}</td>
                  {isAdmin && (
                    <td className="px-3 py-2" onClick={stop}>
                      <CustomMenu ellipsis placement="bottom-end" closeOnSelect ariaLabel="Tuỳ chọn">
                        <CustomMenu.MenuItem onClick={() => setRemoving(p)}>Gỡ khỏi danh mục</CustomMenu.MenuItem>
                      </CustomMenu>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
});
