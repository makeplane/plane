/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useMemo, useState } from "react";
import { orderBy } from "lodash-es";
import { observer } from "mobx-react";
import { CalendarOutline, ExportOutline, RefreshOutline, TableLayoutOutline } from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { setToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
// components
import { ProjectSelect } from "@/components/dropdowns/project/project-select";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useProject } from "@/hooks/store/use-project";
import { useUser, useUserPermissions } from "@/hooks/store/user";
// services
import type { TWorkRecapPreviewResponse, TWorkRecapScope } from "@/services/recap/work-recap.service";
import { workRecapService } from "@/services/recap/work-recap.service";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  workspaceSlug: string;
  defaultAssigneeId?: string;
};

type TDatePreset = "today" | "last_7_days" | "this_month" | "last_month" | "custom";

const STATE_GROUP_OPTIONS = [
  { value: "completed", labelKey: "work_recap.status.completed" },
  { value: "started", labelKey: "work_recap.status.started" },
  { value: "unstarted", labelKey: "work_recap.status.unstarted" },
  { value: "backlog", labelKey: "work_recap.status.backlog" },
  { value: "cancelled", labelKey: "work_recap.status.cancelled" },
] as const;

function toIsoDate(d: Date): string {
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function getPresetRange(preset: Exclude<TDatePreset, "custom">): { start: string; end: string } {
  const now = new Date();
  const end = toIsoDate(now);

  if (preset === "today") {
    return { start: end, end };
  }
  if (preset === "last_7_days") {
    const start = new Date(now);
    start.setDate(start.getDate() - 6);
    return { start: toIsoDate(start), end };
  }
  if (preset === "this_month") {
    const start = new Date(now.getFullYear(), now.getMonth(), 1);
    return { start: toIsoDate(start), end };
  }
  // last_month
  const start = new Date(now.getFullYear(), now.getMonth() - 1, 1);
  const lastDay = new Date(now.getFullYear(), now.getMonth(), 0);
  return { start: toIsoDate(start), end: toIsoDate(lastDay) };
}

export const WorkRecapModal = observer(function WorkRecapModal(props: Props) {
  const { isOpen, onClose, workspaceSlug, defaultAssigneeId } = props;
  const { t } = useTranslation();

  // store hooks
  const { data: currentUser } = useUser();
  const { allowPermissions } = useUserPermissions();
  const { joinedProjectIds, getProjectById } = useProject();
  const {
    workspace: { workspaceMemberIds },
    getUserDetails,
  } = useMember();

  const isWorkspaceAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const joinedProjectSet = useMemo(() => new Set(joinedProjectIds), [joinedProjectIds]);

  const initialRange = useMemo(() => getPresetRange("this_month"), []);

  // filter states
  const [preset, setPreset] = useState<TDatePreset>("this_month");
  const [startDate, setStartDate] = useState<string>(initialRange.start);
  const [endDate, setEndDate] = useState<string>(initialRange.end);
  const [selectedProjects, setSelectedProjects] = useState<string[]>([]);
  const [selectedStateGroups, setSelectedStateGroups] = useState<string[]>(["completed"]);
  const [includeArchived, setIncludeArchived] = useState<boolean>(true);
  const [scope, setScope] = useState<TWorkRecapScope>("mine");
  const [selectedMemberId, setSelectedMemberId] = useState<string>(
    defaultAssigneeId && defaultAssigneeId !== currentUser?.id ? defaultAssigneeId : ""
  );

  // data states
  const [preview, setPreview] = useState<TWorkRecapPreviewResponse | null>(null);
  const [isLoadingPreview, setIsLoadingPreview] = useState<boolean>(false);
  const [isDownloading, setIsDownloading] = useState<boolean>(false);
  const [previewErrorCode, setPreviewErrorCode] = useState<"invalid_date_range" | "preview_failed" | null>(null);
  const [previewErrorMessage, setPreviewErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (defaultAssigneeId && currentUser?.id && defaultAssigneeId !== currentUser.id && isWorkspaceAdmin) {
      setSelectedMemberId(defaultAssigneeId);
    }
  }, [defaultAssigneeId, currentUser?.id, isWorkspaceAdmin]);

  const activeFilters = useMemo(
    () => ({
      start_date: startDate,
      end_date: endDate,
      project_ids: selectedProjects,
      assignee_ids: isWorkspaceAdmin && selectedMemberId ? [selectedMemberId] : [],
      state_groups: selectedStateGroups,
      include_archived: includeArchived,
      scope: isWorkspaceAdmin && !selectedMemberId ? scope : "mine",
    }),
    [
      startDate,
      endDate,
      selectedProjects,
      isWorkspaceAdmin,
      selectedMemberId,
      selectedStateGroups,
      includeArchived,
      scope,
    ]
  );

  const filterSignature = useMemo(() => JSON.stringify(activeFilters), [activeFilters]);

  useEffect(() => {
    if (!isOpen || !workspaceSlug || !startDate || !endDate) return;
    if (startDate > endDate) {
      setPreviewErrorCode("invalid_date_range");
      setPreviewErrorMessage(null);
      setPreview(null);
      setIsLoadingPreview(false);
      return;
    }

    let cancelled = false;
    const timer = setTimeout(() => {
      const fetchPreview = async () => {
        setIsLoadingPreview(true);
        setPreviewErrorCode(null);
        setPreviewErrorMessage(null);
        try {
          const data = await workRecapService.getRecapPreview(workspaceSlug, activeFilters);
          if (!cancelled) {
            setPreview(data);
          }
        } catch (err: unknown) {
          if (cancelled) return;
          const customMsg =
            typeof err === "object" && err !== null && "error" in err && typeof err.error === "string"
              ? err.error
              : null;
          setPreviewErrorMessage(customMsg);
          setPreviewErrorCode(customMsg ? null : "preview_failed");
          setPreview(null);
        } finally {
          if (!cancelled) {
            setIsLoadingPreview(false);
          }
        }
      };
      void fetchPreview();
    }, 200);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
    // Depend on stable filterSignature rather than `t` (which changes identity on every render)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, workspaceSlug, filterSignature]);

  const previewError = previewErrorMessage
    ? previewErrorMessage
    : previewErrorCode
      ? t(`work_recap.errors.${previewErrorCode}`)
      : null;

  const handlePresetClick = (nextPreset: Exclude<TDatePreset, "custom">) => {
    const range = getPresetRange(nextPreset);
    setPreset(nextPreset);
    setStartDate(range.start);
    setEndDate(range.end);
  };

  const handleToggleStateGroup = (group: string) => {
    setSelectedStateGroups((prev) => {
      if (prev.includes(group)) {
        if (prev.length === 1) return prev;
        return prev.filter((item) => item !== group);
      }
      return [...prev, group];
    });
  };

  const handleDownload = async () => {
    if (!workspaceSlug || startDate > endDate) return;
    setIsDownloading(true);
    try {
      const filename = await workRecapService.downloadRecapExcel(workspaceSlug, activeFilters);
      setToast({
        type: "success",
        title: t("work_recap.toasts.success_title"),
        message: t("work_recap.toasts.success_message", { filename }),
      });
    } catch {
      setToast({
        type: "error",
        title: t("error"),
        message: t("work_recap.toasts.error_message"),
      });
    } finally {
      setIsDownloading(false);
    }
  };

  const memberOptions = useMemo(() => {
    if (!workspaceMemberIds) return [];
    const options = workspaceMemberIds
      .map((memberId) => {
        const user = getUserDetails(memberId);
        if (!user) return null;
        const name = `${user.first_name ?? ""} ${user.last_name ?? ""}`.trim() || user.display_name || user.email;
        return { id: memberId, name };
      })
      .filter((item): item is { id: string; name: string } => item !== null);
    return orderBy(options, [(item) => item.name.toLowerCase()], ["asc"]);
  }, [workspaceMemberIds, getUserDetails]);

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open && !isDownloading) onClose();
      }}
    >
      <DialogContent size="lg">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>
                <span className="flex items-center gap-2">
                  <TableLayoutOutline className="size-5 text-accent-primary" />
                  <span>{t("work_recap.modal.title")}</span>
                </span>
              </DialogTitle>
            </DialogHeading>
          </DialogHeader>

          <DialogBody>
            <div className="flex w-full min-w-0 flex-col gap-4">
              <p className="text-body-xs-regular text-tertiary">{t("work_recap.modal.subtitle")}</p>

              {/* Date presets + date pickers */}
              <div className="flex flex-col gap-3 rounded-lg border border-subtle bg-surface-2 p-3">
                <div className="flex flex-wrap items-center gap-1.5">
                  <CalendarOutline className="mr-1 size-4 text-tertiary" />
                  {(["today", "last_7_days", "this_month", "last_month"] as const).map((item) => (
                    <button
                      key={item}
                      type="button"
                      onClick={() => handlePresetClick(item)}
                      className={cn(
                        "rounded-md border px-2.5 py-1 text-caption-sm-medium transition-colors",
                        preset === item
                          ? "border-accent-strong bg-accent-primary/10 text-accent-primary"
                          : "border-subtle bg-surface-1 text-secondary hover:bg-layer-1-hover"
                      )}
                    >
                      {t(`work_recap.presets.${item}`)}
                    </button>
                  ))}
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label className="flex flex-col gap-1">
                    <span className="text-caption-sm-medium text-secondary">{t("work_recap.filters.start_date")}</span>
                    <input
                      type="date"
                      value={startDate}
                      onChange={(e) => {
                        setPreset("custom");
                        setStartDate(e.target.value);
                      }}
                      className="h-9 rounded-md border border-subtle bg-surface-1 px-2.5 text-body-xs-regular text-primary focus:border-accent-strong focus:outline-none"
                    />
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="text-caption-sm-medium text-secondary">{t("work_recap.filters.end_date")}</span>
                    <input
                      type="date"
                      value={endDate}
                      onChange={(e) => {
                        setPreset("custom");
                        setEndDate(e.target.value);
                      }}
                      className="h-9 rounded-md border border-subtle bg-surface-1 px-2.5 text-body-xs-regular text-primary focus:border-accent-strong focus:outline-none"
                    />
                  </label>
                </div>
              </div>

              {/* Project, Status, Member filters */}
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <div className="flex flex-col gap-1.5">
                  <span className="text-caption-sm-medium text-secondary">{t("work_recap.filters.projects")}</span>
                  <ProjectSelect
                    multiple
                    projectList="all"
                    value={selectedProjects}
                    onChange={setSelectedProjects}
                    variant="select-ghost-md"
                    filterOption={(projectId) => joinedProjectSet.has(projectId)}
                    resolveProject={(projectId) => {
                      const project = getProjectById(projectId);
                      if (!project) return { id: projectId, name: projectId };
                      return {
                        id: project.id,
                        name: project.name,
                        identifier: project.identifier,
                        logo_props: project.logo_props,
                      };
                    }}
                    placeholder={t("work_recap.filters.all_projects")}
                    emptyIsValue
                    className="w-full"
                  />
                </div>

                {isWorkspaceAdmin && (
                  <div className="flex flex-col gap-1.5">
                    <span className="text-caption-sm-medium text-secondary">
                      {t("work_recap.filters.member_scope")}
                    </span>
                    <select
                      value={selectedMemberId ? `member:${selectedMemberId}` : `scope:${scope}`}
                      onChange={(e) => {
                        const val = e.target.value;
                        if (val === "scope:mine") {
                          setSelectedMemberId("");
                          setScope("mine");
                        } else if (val === "scope:all") {
                          setSelectedMemberId("");
                          setScope("all");
                        } else if (val.startsWith("member:")) {
                          setSelectedMemberId(val.replace("member:", ""));
                          setScope("mine");
                        }
                      }}
                      className="h-9 rounded-md border border-subtle bg-surface-1 px-2.5 text-body-xs-regular text-primary focus:border-accent-strong focus:outline-none"
                    >
                      <option value="scope:mine">{t("work_recap.filters.my_tasks")}</option>
                      <option value="scope:all">{t("work_recap.filters.all_members")}</option>
                      {memberOptions.map((member) => (
                        <option key={member.id} value={`member:${member.id}`}>
                          {member.name}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </div>

              {/* Status pills + Include archived */}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="mr-1 text-caption-sm-medium text-secondary">{t("work_recap.filters.status")}:</span>
                  {STATE_GROUP_OPTIONS.map((opt) => {
                    const active = selectedStateGroups.includes(opt.value);
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() => handleToggleStateGroup(opt.value)}
                        className={cn(
                          "rounded-full border px-2.5 py-0.5 text-caption-sm-medium transition-colors",
                          active
                            ? "border-accent-strong bg-accent-primary/10 text-accent-primary"
                            : "border-subtle bg-surface-1 text-tertiary hover:text-primary"
                        )}
                      >
                        {t(opt.labelKey)}
                      </button>
                    );
                  })}
                </div>

                <label className="flex cursor-pointer items-center gap-2 text-caption-sm-regular text-secondary">
                  <input
                    type="checkbox"
                    checked={includeArchived}
                    onChange={(e) => setIncludeArchived(e.target.checked)}
                    className="accent-accent-primary size-3.5"
                  />
                  <span>{t("work_recap.filters.include_archived")}</span>
                </label>
              </div>

              {/* Summary KPI cards */}
              {preview && !previewError && (
                <div className="grid grid-cols-3 gap-2.5">
                  <div className="rounded-lg border border-subtle bg-surface-2 px-3 py-2">
                    <div className="text-caption-sm-regular text-tertiary">{t("work_recap.summary.total_tasks")}</div>
                    <div className="text-h4-semibold text-primary">{preview.summary.total_tasks}</div>
                  </div>
                  <div className="rounded-lg border border-subtle bg-surface-2 px-3 py-2">
                    <div className="text-caption-sm-regular text-tertiary">
                      {t("work_recap.summary.completed_tasks")}
                    </div>
                    <div className="text-h4-semibold text-success-primary">{preview.summary.completed_tasks}</div>
                  </div>
                  <div className="rounded-lg border border-subtle bg-surface-2 px-3 py-2">
                    <div className="text-caption-sm-regular text-tertiary">
                      {t("work_recap.summary.projects_involved")}
                    </div>
                    <div className="text-h4-semibold text-primary">{preview.summary.total_projects}</div>
                  </div>
                </div>
              )}

              {/* Preview table */}
              <div className="overflow-hidden rounded-lg border border-subtle bg-surface-1">
                <div className="flex items-center justify-between border-b border-subtle bg-surface-2 px-3 py-2">
                  <span className="text-caption-sm-semibold text-secondary">{t("work_recap.preview.heading")}</span>
                  {preview && preview.total_count > preview.items.length && (
                    <span className="text-caption-sm-regular text-tertiary">
                      {t("work_recap.preview.showing_partial", {
                        shown: preview.items.length,
                        total: preview.total_count,
                      })}
                    </span>
                  )}
                </div>

                <div className="max-h-56 w-full overflow-auto">
                  {isLoadingPreview ? (
                    <div className="flex items-center justify-center gap-2 py-10 text-body-xs-regular text-tertiary">
                      <RefreshOutline className="size-4 animate-spin" />
                      <span>{t("work_recap.preview.loading")}</span>
                    </div>
                  ) : previewError ? (
                    <div className="px-4 py-8 text-center text-body-xs-regular text-danger-primary">{previewError}</div>
                  ) : !preview || preview.items.length === 0 ? (
                    <div className="px-4 py-8 text-center text-body-xs-regular text-tertiary">
                      {t("work_recap.preview.empty")}
                    </div>
                  ) : (
                    <table className="w-full border-collapse text-left text-caption-sm-regular">
                      <thead className="sticky top-0 bg-surface-2 text-tertiary">
                        <tr className="border-b border-subtle">
                          <th className="px-3 py-2 font-medium">{t("work_recap.columns.code")}</th>
                          <th className="px-3 py-2 font-medium">{t("work_recap.columns.title")}</th>
                          <th className="px-3 py-2 font-medium">{t("work_recap.columns.project")}</th>
                          <th className="px-3 py-2 font-medium">{t("work_recap.columns.status")}</th>
                          <th className="px-3 py-2 font-medium">{t("work_recap.columns.start_date")}</th>
                          <th className="px-3 py-2 font-medium">{t("work_recap.columns.completed_at")}</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-subtle">
                        {preview.items.map((item) => (
                          <tr key={item.id} className="hover:bg-layer-1-hover">
                            <td className="font-mono px-3 py-2 whitespace-nowrap text-tertiary">{item.identifier}</td>
                            <td className="max-w-[220px] truncate px-3 py-2 text-primary" title={item.name}>
                              {item.name}
                            </td>
                            <td className="px-3 py-2 whitespace-nowrap text-secondary">{item.project_name}</td>
                            <td className="px-3 py-2 whitespace-nowrap text-secondary">{item.state_name}</td>
                            <td className="px-3 py-2 whitespace-nowrap text-tertiary">{item.start_date || "-"}</td>
                            <td className="px-3 py-2 whitespace-nowrap text-tertiary">
                              {item.completed_at || item.target_date || "-"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </div>
            </div>
          </DialogBody>
        </DialogMain>

        <DialogActions>
          <Button
            variant="ghost"
            size="md"
            stretch="auto"
            type="button"
            label={t("cancel")}
            onClick={onClose}
            disabled={isDownloading}
          />
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            type="button"
            label={isDownloading ? t("work_recap.actions.downloading") : t("work_recap.actions.download_excel")}
            icon={<Icon icon={<ExportOutline className="size-4" />} />}
            iconPosition="start"
            onClick={() => {
              void handleDownload();
            }}
            loading={isDownloading}
            disabled={isLoadingPreview || !!previewError || startDate > endDate}
          />
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
});
