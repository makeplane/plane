/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { useSearchParams } from "react-router";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { Tabs } from "@plane/propel/tabs";
import { Avatar, Loader } from "@plane/ui";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { AddProjectsModal } from "./add-projects-modal";
import { PortfolioStateBadge } from "./badges";
import { formatDateRange } from "./constants";
import { PortfolioFormModal } from "./portfolio-form-modal";
import { PortfolioOverviewTab } from "./overview-tab";
import { PortfolioProgressTab } from "./progress-tab";
import { PortfolioProjectPeek } from "./project-peek";
import { PortfolioProjectsTable } from "./projects-table";
import { PortfolioTimelineTab } from "./timeline-tab";
import { usePortfolio } from "./use-portfolios";

const TABS = [
  { value: "overview", label: "Tổng quan" },
  { value: "projects", label: "Dự án" },
  { value: "timeline", label: "Dòng thời gian" },
  { value: "progress", label: "Tiến độ" },
];

export const PortfolioDetail = observer(function PortfolioDetail() {
  const { workspaceSlug, portfolioId } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const id = portfolioId?.toString() ?? "";
  const { data: portfolio, isLoading, error } = usePortfolio(slug, id);
  const { allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const [searchParams, setSearchParams] = useSearchParams();
  const [editOpen, setEditOpen] = useState(false);
  const [addOpen, setAddOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);

  const tabParam = searchParams.get("tab");
  const tab = TABS.some((t) => t.value === tabParam) ? (tabParam as string) : "overview";
  const peekProject = searchParams.get("peekProject");

  const setParam = (key: string, value: string | null) =>
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (value) next.set(key, value);
        else next.delete(key);
        return next;
      },
      { replace: true }
    );
  const open = (projectId: string) => setParam("peekProject", projectId);

  if (isLoading)
    return (
      <Loader className="space-y-3 p-5">
        <Loader.Item height="32px" width="40%" />
        <Loader.Item height="200px" />
      </Loader>
    );
  if (error || !portfolio)
    return <div className="p-5 text-13 text-danger-primary">Không tải được danh mục hoặc bạn không có quyền xem.</div>;

  const hidden = portfolio.summary.hidden_project_count;

  return (
    <div className="flex h-full w-full flex-col overflow-hidden">
      <PortfolioFormModal isOpen={editOpen} onClose={() => setEditOpen(false)} data={portfolio} />
      <AddProjectsModal isOpen={addOpen} onClose={() => setAddOpen(false)} workspaceSlug={slug} portfolio={portfolio} />
      {portfolio.archived_at && (
        <div role="status" className="border-b border-subtle bg-layer-1 px-5 py-2 text-13 text-secondary">
          Danh mục đã lưu trữ
        </div>
      )}
      <div className="space-y-2 border-b border-subtle px-5 py-4">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="min-w-0 truncate text-18 font-semibold text-primary">{portfolio.name}</h1>
          <PortfolioStateBadge state={portfolio.state} />
          <div className="ml-auto flex items-center gap-2">
            {isAdmin && (
              <>
                <Button variant="secondary" onClick={() => setEditOpen(true)}>
                  Sửa
                </Button>
                {!portfolio.archived_at && (
                  <Button variant="primary" onClick={() => setAddOpen(true)}>
                    Thêm dự án
                  </Button>
                )}
              </>
            )}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-12 text-secondary">
          {portfolio.lead ? (
            <span className="flex items-center gap-1.5">
              <Avatar name={portfolio.lead.display_name} src={portfolio.lead.avatar_url ?? undefined} size="sm" />
              {portfolio.lead.display_name}
            </span>
          ) : (
            <span className="text-tertiary">Chưa có người phụ trách</span>
          )}
          <span>{formatDateRange(portfolio.start_date, portfolio.target_date)}</span>
        </div>
        {portfolio.description && (
          <div>
            <p className={`whitespace-pre-line text-13 text-secondary ${expanded ? "" : "line-clamp-3"}`}>
              {portfolio.description}
            </p>
            {portfolio.description.length > 160 && (
              <button
                type="button"
                onClick={() => setExpanded((v) => !v)}
                className="text-12 text-accent-primary hover:underline"
              >
                {expanded ? "Thu gọn" : "Xem thêm"}
              </button>
            )}
          </div>
        )}
        {hidden > 0 && (
          <p className="text-12 text-tertiary">{hidden} dự án trong danh mục này bạn không có quyền xem.</p>
        )}
      </div>

      <Tabs value={tab} onValueChange={(v) => v && setParam("tab", v)} className="flex min-h-0 flex-1 flex-col">
        <div className="overflow-x-auto px-5 pt-3">
          <Tabs.List>
            {TABS.map((t) => (
              <Tabs.Trigger key={t.value} value={t.value}>
                {t.label}
              </Tabs.Trigger>
            ))}
            <Tabs.Indicator />
          </Tabs.List>
        </div>
        <div className="vertical-scrollbar scrollbar-lg min-h-0 flex-1 overflow-y-auto">
          <Tabs.Content value="overview">
            <PortfolioOverviewTab portfolio={portfolio} onOpenProject={open} />
          </Tabs.Content>
          <Tabs.Content value="projects">
            <PortfolioProjectsTable portfolio={portfolio} onOpenProject={open} onAddProjects={() => setAddOpen(true)} />
          </Tabs.Content>
          <Tabs.Content value="timeline">
            <PortfolioTimelineTab portfolio={portfolio} onOpenProject={open} />
          </Tabs.Content>
          <Tabs.Content value="progress">
            <PortfolioProgressTab portfolio={portfolio} onOpenProject={open} />
          </Tabs.Content>
        </div>
      </Tabs>

      {peekProject && (
        <PortfolioProjectPeek
          workspaceSlug={slug}
          portfolioId={portfolio.id}
          projectId={peekProject}
          onClose={() => setParam("peekProject", null)}
        />
      )}
    </div>
  );
});
