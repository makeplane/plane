/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import {
  ArchiveOutline,
  CloseOutline,
  DeleteOutline,
  EditOutline,
  TransferWorkItemOutline,
} from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { TIssuePriorities } from "@plane/types";
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { setToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
// hooks
import { useIssues } from "@/hooks/store/use-issues";
import { useLabel } from "@/hooks/store/use-label";
import { useMember } from "@/hooks/store/use-member";
import { useMultipleSelectStore } from "@/hooks/store/use-multiple-select-store";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserPermissions } from "@/hooks/store/user";
import { useIssueStoreType } from "@/hooks/use-issue-layout-store";
import type { TSelectionHelper } from "@/hooks/use-multiple-select";
// services
import { IssueService } from "@/services/issue";
// local components
import type { TBulkOperationAction } from "./bulk-wizard-modal";
import { BulkOperationsWizardModal } from "./bulk-wizard-modal";

type Props = {
  className?: string;
  selectionHelpers: TSelectionHelper;
};

const QUICK_PRIORITIES: Array<{ value: TIssuePriorities; label: string }> = [
  { value: "urgent", label: "Urgent" },
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
  { value: "none", label: "None" },
];

const issueService = new IssueService();

export const IssueBulkOperationsRoot = observer(function IssueBulkOperationsRoot(props: Props) {
  const { className, selectionHelpers } = props;
  const { workspaceSlug, projectId } = useParams();
  const { t } = useTranslation();

  // store hooks
  const { isSelectionActive, selectedEntityIds } = useMultipleSelectStore();
  const storeType = useIssueStoreType();
  const { issues: issuesStore } = useIssues(storeType);
  const { getProjectStates } = useProjectState();
  const { getProjectLabels } = useLabel();
  const {
    project: { getProjectMemberIds },
    getUserDetails,
  } = useMember();
  const { allowPermissions } = useUserPermissions();

  // local states
  const [isQuickUpdating, setIsQuickUpdating] = useState(false);
  const [wizardState, setWizardState] = useState<{
    isOpen: boolean;
    action: TBulkOperationAction;
    step: 1 | 2;
  }>({
    isOpen: false,
    action: "edit",
    step: 1,
  });

  const slug = workspaceSlug?.toString() ?? "";
  const pid = projectId?.toString() ?? "";

  const isProjectAdmin =
    !!slug && !!pid && allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, slug, pid);

  const projectStates = useMemo(() => (pid ? (getProjectStates(pid) ?? []) : []), [getProjectStates, pid]);
  const projectLabels = useMemo(() => (pid ? (getProjectLabels(pid) ?? []) : []), [getProjectLabels, pid]);
  const projectMembers = useMemo(() => {
    if (!pid) return [];
    const ids = getProjectMemberIds(pid, false) ?? [];
    return ids
      .map((id) => {
        const user = getUserDetails(id);
        if (!user) return null;
        const name = `${user.first_name ?? ""} ${user.last_name ?? ""}`.trim() || user.display_name || user.email;
        return { id, name };
      })
      .filter((u): u is { id: string; name: string } => Boolean(u));
  }, [getProjectMemberIds, getUserDetails, pid]);

  if (!isSelectionActive || selectionHelpers.isSelectionDisabled || !slug || !pid) return null;

  const runQuickUpdate = async (
    properties: Parameters<typeof issueService.bulkOperations>[2]["properties"],
    modes?: Parameters<typeof issueService.bulkOperations>[2]["modes"]
  ) => {
    setIsQuickUpdating(true);
    try {
      const payload = {
        issue_ids: selectedEntityIds,
        properties,
        modes,
      };
      if ("bulkUpdateProperties" in issuesStore && typeof issuesStore.bulkUpdateProperties === "function") {
        await issuesStore.bulkUpdateProperties(slug, pid, payload);
      } else {
        await issueService.bulkOperations(slug, pid, payload);
      }
      setToast({
        type: "success",
        title: t("bulk_ops.toasts.success_title"),
        message: t("bulk_ops.toasts.edit_success", { count: selectedEntityIds.length }),
      });
      selectionHelpers.handleClearSelection();
    } catch {
      setToast({
        type: "error",
        title: t("error"),
        message: t("bulk_ops.toasts.error_message"),
      });
    } finally {
      setIsQuickUpdating(false);
    }
  };

  return (
    <>
      <BulkOperationsWizardModal
        isOpen={wizardState.isOpen}
        onClose={() => setWizardState((prev) => ({ ...prev, isOpen: false }))}
        workspaceSlug={slug}
        projectId={pid}
        selectedIssueIds={selectedEntityIds}
        initialAction={wizardState.action}
        initialStep={wizardState.step}
        onSuccess={() => selectionHelpers.handleClearSelection()}
      />

      <div className={cn("pointer-events-none sticky bottom-3 left-0 z-[15] flex justify-center px-3.5", className)}>
        <div className="pointer-events-auto flex max-w-full flex-wrap items-center gap-2 rounded-xl border border-strong bg-surface-1 px-3 py-2 shadow-raised-200">
          {/* Selected counter + clear */}
          <div className="flex items-center gap-1.5 border-r border-subtle pr-2">
            <span className="rounded-md bg-accent-primary px-2 py-0.5 text-caption-sm-semibold text-on-color">
              {selectedEntityIds.length}
            </span>
            <span className="text-caption-sm-medium whitespace-nowrap text-primary">{t("bulk_ops.bar.selected")}</span>
            <IconButton
              variant="ghost"
              size="sm"
              aria-label={t("bulk_ops.bar.clear")}
              icon={<Icon icon={<CloseOutline className="size-3.5" />} />}
              onClick={selectionHelpers.handleClearSelection}
              disabled={isQuickUpdating}
            />
          </div>

          {/* Quick State */}
          <select
            aria-label={t("common.state")}
            value=""
            disabled={isQuickUpdating}
            onChange={(e) => {
              if (e.target.value) void runQuickUpdate({ state_id: e.target.value });
            }}
            className="h-8 rounded-md border border-subtle bg-surface-2 px-2 text-caption-sm-medium text-secondary hover:text-primary"
          >
            <option value="">{t("common.state")}...</option>
            {projectStates.map((st) => (
              <option key={st.id} value={st.id}>
                {st.name}
              </option>
            ))}
          </select>

          {/* Quick Priority */}
          <select
            aria-label={t("common.priority")}
            value=""
            disabled={isQuickUpdating}
            onChange={(e) => {
              if (e.target.value) void runQuickUpdate({ priority: e.target.value as TIssuePriorities });
            }}
            className="h-8 rounded-md border border-subtle bg-surface-2 px-2 text-caption-sm-medium text-secondary hover:text-primary"
          >
            <option value="">{t("common.priority")}...</option>
            {QUICK_PRIORITIES.map((p) => (
              <option key={p.value} value={p.value}>
                {p.label}
              </option>
            ))}
          </select>

          {/* Quick Add Assignee */}
          {projectMembers.length > 0 && (
            <select
              aria-label={t("common.assignees")}
              value=""
              disabled={isQuickUpdating}
              onChange={(e) => {
                if (e.target.value) void runQuickUpdate({ assignee_ids: [e.target.value] }, { assignee_ids: "add" });
              }}
              className="h-8 rounded-md border border-subtle bg-surface-2 px-2 text-caption-sm-medium text-secondary hover:text-primary"
            >
              <option value="">+ {t("common.assignee")}</option>
              {projectMembers.map((member) => (
                <option key={member.id} value={member.id}>
                  {member.name}
                </option>
              ))}
            </select>
          )}

          {/* Quick Add Label */}
          {projectLabels.length > 0 && (
            <select
              aria-label={t("common.labels")}
              value=""
              disabled={isQuickUpdating}
              onChange={(e) => {
                if (e.target.value) void runQuickUpdate({ label_ids: [e.target.value] }, { label_ids: "add" });
              }}
              className="h-8 rounded-md border border-subtle bg-surface-2 px-2 text-caption-sm-medium text-secondary hover:text-primary"
            >
              <option value="">+ {t("common.label")}</option>
              {projectLabels.map((lbl) => (
                <option key={lbl.id} value={lbl.id}>
                  {lbl.name}
                </option>
              ))}
            </select>
          )}

          {/* Action Buttons */}
          <div className="flex items-center gap-1.5 border-l border-subtle pl-2">
            <Button
              variant="primary"
              size="sm"
              stretch="auto"
              type="button"
              disabled={isQuickUpdating}
              label={t("bulk_ops.bar.wizard")}
              icon={<Icon icon={<EditOutline className="size-3.5" />} />}
              iconPosition="start"
              onClick={() => setWizardState({ isOpen: true, action: "edit", step: 1 })}
            />
            <Button
              variant="secondary"
              size="sm"
              stretch="auto"
              type="button"
              disabled={isQuickUpdating}
              label={t("bulk_ops.bar.move")}
              icon={<Icon icon={<TransferWorkItemOutline className="size-3.5" />} />}
              iconPosition="start"
              onClick={() => setWizardState({ isOpen: true, action: "move", step: 2 })}
            />
            <Button
              variant="secondary"
              size="sm"
              stretch="auto"
              type="button"
              disabled={isQuickUpdating}
              label={t("bulk_ops.bar.archive")}
              icon={<Icon icon={<ArchiveOutline className="size-3.5" />} />}
              iconPosition="start"
              onClick={() => setWizardState({ isOpen: true, action: "archive", step: 2 })}
            />
            {isProjectAdmin && (
              <Button
                variant="danger-outline"
                size="sm"
                stretch="auto"
                type="button"
                disabled={isQuickUpdating}
                label={t("bulk_ops.bar.delete")}
                icon={<Icon icon={<DeleteOutline className="size-3.5" />} />}
                iconPosition="start"
                onClick={() => setWizardState({ isOpen: true, action: "delete", step: 2 })}
              />
            )}
          </div>
        </div>
      </div>
    </>
  );
});
