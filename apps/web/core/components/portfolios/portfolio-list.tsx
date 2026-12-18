/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { SearchIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { AlertModalCore, Avatar, CircularProgressIndicator, CustomMenu, CustomSelect, Loader } from "@plane/ui";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import { portfolioService } from "@/services/bih-portfolio.service";
// local imports
import { PortfolioStateBadge } from "./badges";
import { PORTFOLIO_STATE_OPTIONS, formatDateRange } from "./constants";
import { PortfolioFormModal } from "./portfolio-form-modal";
import type { TPortfolio, TPortfolioState } from "./types";
import { mutatePortfolios, usePortfolios } from "./use-portfolios";

type TSort = "updated" | "created" | "name" | "target";
const SORT_OPTIONS: { value: TSort; label: string }[] = [
  { value: "updated", label: "Cập nhật gần nhất" },
  { value: "created", label: "Mới tạo" },
  { value: "name", label: "Tên A→Z" },
  { value: "target", label: "Hạn gần nhất" },
];

const sortPortfolios = (list: TPortfolio[], sort: TSort) =>
  [...list].sort((a, b) => {
    switch (sort) {
      case "created":
        return b.created_at.localeCompare(a.created_at);
      case "name":
        return a.name.localeCompare(b.name, "vi");
      case "target":
        // nulls last
        if (!a.target_date) return b.target_date ? 1 : 0;
        if (!b.target_date) return -1;
        return a.target_date.localeCompare(b.target_date);
      default:
        return b.updated_at.localeCompare(a.updated_at);
    }
  });

export const PortfolioList = observer(function PortfolioList() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const { allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const { data, isLoading, error } = usePortfolios(slug);
  // states
  const [query, setQuery] = useState("");
  const [stateFilter, setStateFilter] = useState<TPortfolioState | "all">("all");
  const [showArchived, setShowArchived] = useState(false);
  const [sort, setSort] = useState<TSort>("updated");
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<TPortfolio | undefined>();
  const [deleting, setDeleting] = useState<TPortfolio | undefined>();
  const [isDeleting, setIsDeleting] = useState(false);

  const items = useMemo(() => {
    const q = query.trim().toLowerCase();
    const filtered = (data ?? []).filter(
      (p) =>
        (showArchived || !p.archived_at) &&
        (stateFilter === "all" || p.state === stateFilter) &&
        (!q || p.name.toLowerCase().includes(q))
    );
    return sortPortfolios(filtered, sort);
  }, [data, query, stateFilter, showArchived, sort]);

  const openCreate = () => {
    setEditing(undefined);
    setFormOpen(true);
  };

  const toggleArchive = async (p: TPortfolio) => {
    try {
      await portfolioService.update(slug, p.id, { archived: !p.archived_at });
      await mutatePortfolios(slug, { portfolioId: p.id });
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Thành công",
        message: p.archived_at ? "Đã bỏ lưu trữ danh mục." : "Đã lưu trữ danh mục.",
      });
    } catch (err: any) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Lỗi", message: err?.error ?? "Không thể cập nhật danh mục." });
    }
  };

  const confirmDelete = async () => {
    if (!deleting) return;
    setIsDeleting(true);
    try {
      await portfolioService.remove(slug, deleting.id);
      await mutatePortfolios(slug, { portfolioId: deleting.id });
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Thành công", message: "Đã xoá danh mục." });
      setDeleting(undefined);
    } catch (err: any) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Lỗi", message: err?.error ?? "Không thể xoá danh mục." });
    } finally {
      setIsDeleting(false);
    }
  };

  if (isLoading)
    return (
      <Loader className="space-y-2 p-5">
        <Loader.Item height="56px" />
        <Loader.Item height="56px" />
        <Loader.Item height="56px" />
      </Loader>
    );

  if (error && !data) return <div className="p-5 text-13 text-danger-primary">Không tải được danh sách danh mục.</div>;

  const isEmpty = (data ?? []).length === 0;

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      <PortfolioFormModal isOpen={formOpen} onClose={() => setFormOpen(false)} data={editing} />
      <AlertModalCore
        isOpen={!!deleting}
        handleClose={() => setDeleting(undefined)}
        handleSubmit={confirmDelete}
        isSubmitting={isDeleting}
        title="Xoá danh mục"
        content="Xoá danh mục này? Các dự án bên trong KHÔNG bị xoá."
        primaryButtonText={{ loading: "Đang xoá", default: "Xoá" }}
        secondaryButtonText="Huỷ"
      />
      {isEmpty ? (
        <div className="flex h-full flex-col items-center justify-center gap-3 p-5 text-center">
          <p className="text-14 font-medium text-primary">
            {isAdmin ? "Chưa có danh mục nào. Hãy tạo danh mục đầu tiên để gom các dự án lại." : "Chưa có danh mục nào."}
          </p>
          {isAdmin && (
            <Button variant="primary" onClick={openCreate}>
              Tạo danh mục
            </Button>
          )}
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2 border-b border-subtle px-5 py-3">
            <div className="flex h-8 min-w-48 flex-1 items-center gap-2 rounded-md border border-subtle px-2 md:max-w-xs">
              <SearchIcon className="text-secondary" width={14} height={14} strokeWidth={2} />
              <input
                aria-label="Tìm danh mục"
                className="w-full bg-transparent text-13 text-secondary placeholder:text-placeholder focus:outline-none"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Tìm theo tên"
              />
            </div>
            <CustomSelect
              value={stateFilter}
              onChange={setStateFilter}
              label={
                <span className="text-13">
                  {stateFilter === "all"
                    ? "Mọi trạng thái"
                    : PORTFOLIO_STATE_OPTIONS.find((o) => o.value === stateFilter)?.label}
                </span>
              }
              input
            >
              <CustomSelect.Option value="all">Mọi trạng thái</CustomSelect.Option>
              {PORTFOLIO_STATE_OPTIONS.map((o) => (
                <CustomSelect.Option key={o.value} value={o.value}>
                  {o.label}
                </CustomSelect.Option>
              ))}
            </CustomSelect>
            <CustomSelect
              value={sort}
              onChange={setSort}
              label={<span className="text-13">{SORT_OPTIONS.find((o) => o.value === sort)?.label}</span>}
              input
            >
              {SORT_OPTIONS.map((o) => (
                <CustomSelect.Option key={o.value} value={o.value}>
                  {o.label}
                </CustomSelect.Option>
              ))}
            </CustomSelect>
            <label className="flex items-center gap-2 text-13 text-secondary">
              <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />
              Hiện đã lưu trữ
            </label>
            {isAdmin && (
              <Button variant="primary" className="ml-auto" onClick={openCreate}>
                Tạo danh mục
              </Button>
            )}
          </div>
          <div className="vertical-scrollbar scrollbar-lg flex-1 overflow-y-auto">
            {items.length === 0 ? (
              <p className="p-5 text-13 text-tertiary">Không có danh mục phù hợp.</p>
            ) : (
              <ul>
                {items.map((p) => (
                  <li
                    key={p.id}
                    className="flex flex-col gap-3 border-b border-subtle px-5 py-3 hover:bg-layer-transparent-hover md:flex-row md:items-center"
                  >
                    <div className="flex min-w-0 flex-1 flex-col gap-1">
                      <Link
                        href={`/${slug}/portfolios/${p.id}`}
                        className="truncate text-14 font-medium text-primary hover:underline"
                      >
                        {p.name}
                      </Link>
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                        <PortfolioStateBadge state={p.state} />
                        {p.archived_at && <span className="text-11 text-tertiary">Đã lưu trữ</span>}
                        <span className="text-11 text-tertiary">{formatDateRange(p.start_date, p.target_date)}</span>
                      </div>
                    </div>
                    <div className="flex w-full items-center gap-2 text-13 text-secondary md:w-44">
                      {p.lead ? (
                        <>
                          <Avatar name={p.lead.display_name} src={p.lead.avatar_url ?? undefined} size="sm" />
                          <span className="truncate">{p.lead.display_name}</span>
                        </>
                      ) : (
                        <span className="text-tertiary">Chưa có người phụ trách</span>
                      )}
                    </div>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-12 text-secondary md:w-72">
                      <span>
                        {p.summary.total_projects} dự án
                        {p.summary.hidden_project_count > 0 && ` (+${p.summary.hidden_project_count} ẩn)`}
                      </span>
                      {p.summary.at_risk_projects > 0 && (
                        <span className="text-warning-primary">Có rủi ro {p.summary.at_risk_projects}</span>
                      )}
                      {p.summary.overdue_projects > 0 && (
                        <span className="text-danger-primary">Trễ hạn {p.summary.overdue_projects}</span>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <CircularProgressIndicator size={32} percentage={p.summary.percent} strokeWidth={3} />
                      <span className="w-9 text-12 text-secondary">{p.summary.percent}%</span>
                      {isAdmin && (
                        <CustomMenu ellipsis placement="bottom-end" closeOnSelect ariaLabel="Tuỳ chọn">
                          <CustomMenu.MenuItem
                            onClick={() => {
                              setEditing(p);
                              setFormOpen(true);
                            }}
                          >
                            Sửa
                          </CustomMenu.MenuItem>
                          <CustomMenu.MenuItem onClick={() => toggleArchive(p)}>
                            {p.archived_at ? "Bỏ lưu trữ" : "Lưu trữ"}
                          </CustomMenu.MenuItem>
                          <CustomMenu.MenuItem onClick={() => setDeleting(p)}>
                            <span className="text-danger-primary">Xoá</span>
                          </CustomMenu.MenuItem>
                        </CustomMenu>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </div>
  );
});
