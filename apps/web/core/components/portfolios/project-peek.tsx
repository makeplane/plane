/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useId, useRef, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Button, getButtonStyling } from "@plane/propel/button";
import { Logo } from "@plane/propel/emoji-icon-picker";
import { CloseIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { AlertModalCore, Avatar, CircularProgressIndicator, CustomSelect, Loader } from "@plane/ui";
import { cn, renderFormattedPayloadDate } from "@plane/utils";
// components
import { DateDropdown } from "@/components/dropdowns/date";
import { CreateUpdateIssueModal } from "@/components/issues/issue-modal/modal";
// hooks
import { useUser } from "@/hooks/store/user";
import { portfolioService } from "@/services/bih-portfolio.service";
// local imports
import { HealthBadge, PriorityBadge, ProjectStateBadge } from "./badges";
import {
  HEALTH_OPTIONS,
  MODULE_STATUS_LABEL,
  PRIORITY_OPTIONS,
  PROJECT_STATE_OPTIONS,
  formatDate,
  formatRelative,
  todayString,
} from "./constants";
import type {
  TPortfolioProjectDetail,
  TProjectHealth,
  TProjectHealthUpdate,
  TProjectPlanningPayload,
  TProjectPlanningState,
  TProjectPriority,
} from "./types";
import { mutatePortfolios, usePortfolioProjectDetail } from "./use-portfolios";

type Props = { workspaceSlug: string; portfolioId: string; projectId: string; onClose: () => void };

const ROLE_LABEL: Record<number, string> = { 20: "Quản trị", 15: "Thành viên", 5: "Khách" };
const MEMBERS_SHOWN = 12;

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-2 border-t border-subtle pt-3">
      <h3 className="text-13 font-medium text-primary">{title}</h3>
      {children}
    </section>
  );
}

function HealthRadios(props: { name: string; value: TProjectHealth; onChange: (v: TProjectHealth) => void }) {
  return (
    <div role="radiogroup" aria-label="Sức khoẻ" className="flex flex-wrap gap-3">
      {HEALTH_OPTIONS.map((o) => (
        <label key={o.value} className={cn("flex items-center gap-1.5 text-12", o.text)}>
          <input
            type="radio"
            name={props.name}
            checked={props.value === o.value}
            onChange={() => props.onChange(o.value)}
          />
          {o.label}
        </label>
      ))}
    </div>
  );
}

const verbText = (a: TPortfolioProjectDetail["activity"][number]) => {
  if (a.verb === "created") return "đã tạo";
  if (a.verb === "updated") return a.field ? `đã cập nhật ${a.field}` : "đã cập nhật";
  return `đã ${a.verb}`;
};

export const PortfolioProjectPeek = observer(function PortfolioProjectPeek(props: Props) {
  const { workspaceSlug: slug, portfolioId, projectId, onClose } = props;
  const { data: user } = useUser();
  const pathname = usePathname();
  const radioName = useId();
  const panelRef = useRef<HTMLElement>(null);
  const initialPath = useRef(pathname);
  const { data: project, error, isLoading } = usePortfolioProjectDetail(slug, projectId);

  const [createOpen, setCreateOpen] = useState(false);
  const [deleting, setDeleting] = useState<TProjectHealthUpdate | undefined>();
  const [isDeleting, setIsDeleting] = useState(false);
  const [health, setHealth] = useState<TProjectHealth>("on_track");
  const [text, setText] = useState("");
  const [posting, setPosting] = useState(false);
  const [editing, setEditing] = useState<{ id: string; health: TProjectHealth; description: string } | undefined>();
  const [saving, setSaving] = useState(false);

  const modalOpen = createOpen || !!deleting;

  useEffect(() => panelRef.current?.focus(), [projectId]);
  useEffect(() => {
    if (pathname !== initialPath.current) onClose();
  }, [pathname, onClose]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !modalOpen && !e.defaultPrevented) onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose, modalOpen]);

  const refresh = () => mutatePortfolios(slug, { portfolioId, projectId });
  const fail = (err: any, fallback: string) =>
    setToast({ type: TOAST_TYPE.ERROR, title: "Lỗi", message: err?.error ?? fallback });
  const ok = (message: string) => setToast({ type: TOAST_TYPE.SUCCESS, title: "Thành công", message });

  const updatePlanning = async (data: TProjectPlanningPayload) => {
    try {
      await portfolioService.updatePlanning(slug, projectId, data);
      await refresh();
    } catch (err) {
      fail(err, "Không thể cập nhật dự án.");
    }
  };

  const postUpdate = async () => {
    setPosting(true);
    try {
      await portfolioService.createHealthUpdate(slug, projectId, { health, description: text.trim() });
      setText("");
      await refresh();
      ok("Đã đăng cập nhật.");
    } catch (err) {
      fail(err, "Không thể đăng cập nhật.");
    } finally {
      setPosting(false);
    }
  };

  const saveEdit = async () => {
    if (!editing) return;
    setSaving(true);
    try {
      await portfolioService.updateHealthUpdate(slug, projectId, editing.id, {
        health: editing.health,
        description: editing.description.trim(),
      });
      setEditing(undefined);
      await refresh();
      ok("Đã sửa cập nhật.");
    } catch (err) {
      fail(err, "Không thể sửa cập nhật.");
    } finally {
      setSaving(false);
    }
  };

  const confirmDelete = async () => {
    if (!deleting) return;
    setIsDeleting(true);
    try {
      await portfolioService.deleteHealthUpdate(slug, projectId, deleting.id);
      setDeleting(undefined);
      await refresh();
      ok("Đã xoá cập nhật.");
    } catch (err) {
      fail(err, "Không thể xoá cập nhật.");
    } finally {
      setIsDeleting(false);
    }
  };

  const base = `/${slug}/projects/${projectId}`;
  const membersHref = `/${slug}/settings/projects/${projectId}/members/`;
  const isAdmin = project?.my_role === 20;
  const canWrite = project?.my_role === 15 || project?.my_role === 20;
  const editable = isAdmin && !project?.archived_at;
  const today = todayString();
  const linkCls = "text-accent-primary hover:underline";

  const renderBody = (p: TPortfolioProjectDetail) => (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-13">
        <Link className={linkCls} href={`${base}/issues/`}>Việc</Link>
        <Link className={linkCls} href={`${base}/cycles/`}>Chu kỳ</Link>
        <Link className={linkCls} href={`${base}/modules/`}>Module</Link>
        <Link className={linkCls} href={membersHref}>Thành viên</Link>
      </div>

      <Section title="Thông tin">
        <dl className="grid grid-cols-[100px_1fr] items-center gap-x-2 gap-y-1.5 text-13 text-secondary">
          <dt>Trạng thái</dt>
          <dd>
            {editable ? (
              <CustomSelect
                value={p.planning.state}
                onChange={(v: TProjectPlanningState) => updatePlanning({ state: v })}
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
          </dd>
          <dt>Ưu tiên</dt>
          <dd>
            {editable ? (
              <CustomSelect
                value={p.planning.priority}
                onChange={(v: TProjectPriority) => updatePlanning({ priority: v })}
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
          </dd>
          <dt>Bắt đầu</dt>
          <dd>
            {editable ? (
              <DateDropdown
                value={p.planning.start_date}
                onChange={(d) => updatePlanning({ start_date: d ? renderFormattedPayloadDate(d) : null })}
                buttonVariant="transparent-with-text"
                placeholder="Bắt đầu"
                maxDate={p.planning.target_date ? new Date(`${p.planning.target_date}T00:00:00`) : undefined}
              />
            ) : (
              formatDate(p.planning.start_date)
            )}
          </dd>
          <dt>Hạn</dt>
          <dd>
            {editable ? (
              <DateDropdown
                value={p.planning.target_date}
                onChange={(d) => updatePlanning({ target_date: d ? renderFormattedPayloadDate(d) : null })}
                buttonVariant="transparent-with-text"
                placeholder="Hạn"
                minDate={p.planning.start_date ? new Date(`${p.planning.start_date}T00:00:00`) : undefined}
              />
            ) : (
              formatDate(p.planning.target_date)
            )}
          </dd>
          <dt>Phụ trách</dt>
          <dd>{p.project_lead?.display_name ?? "—"}</dd>
        </dl>
      </Section>

      <Section title="Tiến độ">
        <div className="flex items-center gap-4">
          <CircularProgressIndicator size={56} percentage={p.progress.percent} strokeWidth={4}>
            <span className="text-11 text-secondary">{p.progress.percent}%</span>
          </CircularProgressIndicator>
          <ul className="grid flex-1 grid-cols-2 gap-x-3 gap-y-1 text-12 text-secondary">
            <li>Backlog: {p.progress.backlog}</li>
            <li>Chưa bắt đầu: {p.progress.unstarted}</li>
            <li>Đang làm: {p.progress.started}</li>
            <li>Hoàn thành: {p.progress.completed}</li>
            <li>Đã huỷ: {p.progress.cancelled}</li>
            <li className={p.progress.overdue > 0 ? "text-danger-primary" : undefined}>
              Việc trễ: {p.progress.overdue}
            </li>
          </ul>
        </div>
        {p.active_cycle && (
          <p className="text-12 text-secondary">
            Chu kỳ đang chạy:{" "}
            <Link className={linkCls} href={`${base}/cycles/${p.active_cycle.id}`}>
              {p.active_cycle.name}
            </Link>{" "}
            (đến {formatDate(p.active_cycle.end_date)})
          </p>
        )}
      </Section>

      <Section title="Sức khoẻ & cập nhật">
        <HealthBadge health={p.health} />
        {canWrite && (
          <div className="flex flex-col gap-2 rounded-md border border-subtle p-2">
            <HealthRadios name={`${radioName}-new`} value={health} onChange={setHealth} />
            <textarea
              aria-label="Nội dung cập nhật"
              placeholder="Nội dung cập nhật"
              rows={3}
              value={text}
              onChange={(e) => setText(e.target.value)}
              className="w-full rounded-md border border-subtle bg-transparent p-2 text-13 text-primary placeholder:text-placeholder focus:outline-none"
            />
            <Button variant="primary" className="self-end" disabled={posting} onClick={postUpdate}>
              {posting ? "Đang đăng" : "Đăng cập nhật"}
            </Button>
          </div>
        )}
        {p.updates.length === 0 && <p className="text-12 text-tertiary">Chưa có cập nhật nào.</p>}
        <ul className="flex flex-col gap-3">
          {p.updates.map((u) => {
            const isAuthor = !!user?.id && u.created_by?.id === user.id;
            const isEditing = editing?.id === u.id;
            return (
              <li key={u.id} className="flex flex-col gap-1 rounded-md border border-subtle p-2">
                <div className="flex flex-wrap items-center gap-2 text-12 text-secondary">
                  <Avatar name={u.created_by?.display_name ?? "?"} src={u.created_by?.avatar_url ?? undefined} size="sm" />
                  <span className="font-medium text-primary">{u.created_by?.display_name ?? "Không rõ"}</span>
                  <span>{formatRelative(u.created_at)}</span>
                  <HealthBadge health={u.health} />
                </div>
                {isEditing && editing ? (
                  <div className="flex flex-col gap-2">
                    <HealthRadios
                      name={`${radioName}-${u.id}`}
                      value={editing.health}
                      onChange={(v) => setEditing({ ...editing, health: v })}
                    />
                    <textarea
                      aria-label="Nội dung cập nhật"
                      rows={3}
                      value={editing.description}
                      onChange={(e) => setEditing({ ...editing, description: e.target.value })}
                      className="w-full rounded-md border border-subtle bg-transparent p-2 text-13 text-primary focus:outline-none"
                    />
                    <div className="flex justify-end gap-2">
                      <Button variant="secondary" disabled={saving} onClick={() => setEditing(undefined)}>
                        Huỷ
                      </Button>
                      <Button variant="primary" disabled={saving} onClick={saveEdit}>
                        {saving ? "Đang lưu" : "Lưu"}
                      </Button>
                    </div>
                  </div>
                ) : (
                  <>
                    {u.description && <p className="text-13 whitespace-pre-line text-secondary">{u.description}</p>}
                    <p className="text-11 text-tertiary">
                      {u.completed_issues}/{u.total_issues} việc hoàn thành
                    </p>
                    {(isAuthor || isAdmin) && (
                      <div className="flex gap-3 text-12">
                        {isAuthor && (
                          <button
                            type="button"
                            className={linkCls}
                            onClick={() => setEditing({ id: u.id, health: u.health, description: u.description })}
                          >
                            Sửa
                          </button>
                        )}
                        <button
                          type="button"
                          className="text-danger-primary hover:underline"
                          onClick={() => setDeleting(u)}
                        >
                          Xoá
                        </button>
                      </div>
                    )}
                  </>
                )}
              </li>
            );
          })}
        </ul>
      </Section>

      <Section title="Mốc (module có hạn)">
        {p.milestones.length === 0 && <p className="text-12 text-tertiary">Chưa có mốc nào.</p>}
        <ul className="flex flex-col gap-1.5">
          {p.milestones.map((m) => {
            const late = !!m.target_date && m.target_date < today && m.percent < 100;
            return (
              <li key={m.id} className="flex flex-wrap items-center gap-x-3 text-12 text-secondary">
                <Link className={cn(linkCls, "min-w-0 flex-1 truncate")} href={`${base}/modules/${m.id}`}>
                  {m.name}
                </Link>
                <span>{MODULE_STATUS_LABEL[m.status] ?? m.status}</span>
                <span>{formatDate(m.target_date)}</span>
                {late && <span className="font-medium text-danger-primary">Trễ</span>}
                <span>{m.percent}%</span>
              </li>
            );
          })}
        </ul>
      </Section>

      <Section title="Chu kỳ">
        {p.cycles.length === 0 && <p className="text-12 text-tertiary">Chưa có chu kỳ nào.</p>}
        <ul className="flex flex-col gap-1.5">
          {p.cycles.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center gap-x-3 text-12 text-secondary">
              <Link className={cn(linkCls, "min-w-0 flex-1 truncate")} href={`${base}/cycles/${c.id}`}>
                {c.name}
              </Link>
              <span>
                {formatDate(c.start_date)} – {formatDate(c.end_date)}
              </span>
            </li>
          ))}
        </ul>
      </Section>

      <Section title={`Thành viên (${p.members.length})`}>
        <ul className="flex flex-col gap-1.5">
          {p.members.slice(0, MEMBERS_SHOWN).map((m) => (
            <li key={m.id} className="flex items-center gap-2 text-12 text-secondary">
              <Avatar name={m.display_name} src={m.avatar_url ?? undefined} size="sm" />
              <span className="min-w-0 flex-1 truncate text-primary">{m.display_name}</span>
              <span>{ROLE_LABEL[m.role] ?? "—"}</span>
            </li>
          ))}
        </ul>
        {p.members.length > MEMBERS_SHOWN && (
          <Link className={cn(linkCls, "text-12")} href={membersHref}>
            Xem tất cả
          </Link>
        )}
      </Section>

      <Section title="Hoạt động gần đây">
        {p.activity.length === 0 && <p className="text-12 text-tertiary">Chưa có hoạt động nào.</p>}
        <ul className="flex flex-col gap-2">
          {p.activity.map((a) => (
            <li key={a.id} className="text-12 text-secondary">
              <span className="font-medium text-primary">{a.actor?.display_name ?? "Ai đó"}</span> {verbText(a)}
              {a.issue && (
                <>
                  {" "}
                  <Link
                    className={linkCls}
                    href={`/${slug}/browse/${p.identifier}-${a.issue.sequence_id}/`}
                  >
                    {p.identifier}-{a.issue.sequence_id} {a.issue.name}
                  </Link>
                </>
              )}
              <span className="text-tertiary"> · {formatRelative(a.created_at)}</span>
            </li>
          ))}
        </ul>
      </Section>
    </div>
  );

  return (
    <>
      <div aria-hidden className="fixed inset-0 z-20 bg-backdrop md:hidden" onClick={onClose} />
      <aside
        ref={panelRef}
        tabIndex={-1}
        aria-label="Chi tiết dự án"
        className="fixed inset-y-0 right-0 z-30 flex w-full flex-col gap-3 overflow-y-auto border-l border-subtle bg-surface-1 p-5 shadow-raised-200 focus:outline-none md:w-[480px]"
      >
        <AlertModalCore
          isOpen={!!deleting}
          handleClose={() => setDeleting(undefined)}
          handleSubmit={confirmDelete}
          isSubmitting={isDeleting}
          title="Xoá cập nhật"
          content="Xoá cập nhật sức khoẻ này? Không thể hoàn tác."
          primaryButtonText={{ loading: "Đang xoá", default: "Xoá" }}
          secondaryButtonText="Huỷ"
        />
        {canWrite && (
          <CreateUpdateIssueModal
            isOpen={createOpen}
            onClose={() => setCreateOpen(false)}
            data={{ project_id: projectId }}
            onSubmit={async () => {
              await refresh();
            }}
          />
        )}
        <div className="flex items-start gap-2">
          {project && <Logo logo={project.logo_props} size={20} />}
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-16 font-medium text-primary">{project?.name ?? "Dự án"}</h2>
            {project && (
              <p className="text-12 text-tertiary">
                {project.identifier} · {project.network === 2 ? "Công khai" : "Riêng tư"}
              </p>
            )}
          </div>
          <button
            type="button"
            aria-label="Đóng"
            onClick={onClose}
            className="text-secondary hover:text-primary"
          >
            <CloseIcon className="size-4" />
          </button>
        </div>
        {project && (
          <div className="flex flex-wrap gap-2">
            <Link href={`${base}/issues/`} className={getButtonStyling("secondary", "base")}>
              Mở dự án
            </Link>
            {canWrite && (
              <Button variant="primary" onClick={() => setCreateOpen(true)}>
                Tạo việc
              </Button>
            )}
          </div>
        )}
        {isLoading && (
          <Loader className="space-y-3">
            <Loader.Item height="24px" width="60%" />
            <Loader.Item height="120px" />
            <Loader.Item height="120px" />
          </Loader>
        )}
        {!isLoading && (error || !project) && (
          <p className="text-13 text-danger-primary">Không tìm thấy hoặc bạn không có quyền xem dự án này.</p>
        )}
        {project && renderBody(project)}
      </aside>
    </>
  );
});
