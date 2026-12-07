/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// ui
import { Button } from "@makeplane/propel/components/button";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { ARCHIVABLE_STATE_GROUPS, EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { TIssue, TIssuePriorities } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { MemberSelect } from "@/components/dropdowns/member/member-select";
import { PrioritySelect } from "@/components/dropdowns/priority/priority-select";
import { StateSelect } from "@/components/dropdowns/state/state-select";
// hooks
import { useMultipleSelectStore } from "@/hooks/store/use-multiple-select-store";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserPermissions } from "@/hooks/store/user";
import { useIssueStoreType, useIssuesStore } from "@/hooks/use-issue-layout-store";
import { useIssuesActions } from "@/hooks/use-issues-actions";
import type { TSelectionHelper } from "@/hooks/use-multiple-select";

type Props = {
  className?: string;
  selectionHelpers: TSelectionHelper;
};

type TBulkAction = (workspaceSlug: string, projectId: string, issueIds: string[]) => Promise<unknown>;

/** los tickets agrupados por proyecto: el servidor borra y archiva de a un proyecto por vez */
const byProject = (issues: TIssue[]) =>
  issues.reduce<Record<string, string[]>>((groups, issue) => {
    if (issue.project_id) (groups[issue.project_id] ??= []).push(issue.id);
    return groups;
  }, {});

/**
 * barra de abajo para cambiar varios tickets juntos: estado, prioridad, responsable, archivar y borrar. aparece al marcar
 * uno o más. estado y responsable solo si son todos del mismo proyecto; archivar, solo los terminados o cancelados;
 * borrar varios, solo quien administra el proyecto
 */
export const IssueBulkOperationsRoot = observer(function IssueBulkOperationsRoot(props: Props) {
  const { className, selectionHelpers } = props;
  // states
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const [isWorking, setIsWorking] = useState(false);
  // router
  const { workspaceSlug } = useParams();
  // translation
  const { t } = useTranslation();
  // store hooks
  const { isSelectionActive, selectedEntityIds } = useMultipleSelectStore();
  const { issueMap, issues } = useIssuesStore();
  const { getStateById } = useProjectState();
  const { allowPermissions } = useUserPermissions();
  const { updateIssue } = useIssuesActions(useIssueStoreType());

  if (!isSelectionActive || selectionHelpers.isSelectionDisabled || !workspaceSlug) return null;

  const archiveBulkIssues = (issues as { archiveBulkIssues?: TBulkAction }).archiveBulkIssues;
  const removeBulkIssues = (issues as { removeBulkIssues?: TBulkAction }).removeBulkIssues;
  const selected = selectedEntityIds.map((id) => issueMap[id]).filter((issue): issue is TIssue => !!issue);
  const projectIds = [...new Set(selected.map((issue) => issue.project_id).filter((id): id is string => !!id))];
  const isAllowed = (roles: EUserPermissions[]) =>
    projectIds.every((projectId) =>
      allowPermissions(roles, EUserPermissionsLevel.PROJECT, workspaceSlug.toString(), projectId)
    );
  // archivar es para quien edita; borrar varios juntos, plane lo deja solo a quien administra el proyecto
  const canArchive = !!archiveBulkIssues && isAllowed([EUserPermissions.ADMIN, EUserPermissions.MEMBER]);
  const canDelete = !!removeBulkIssues && isAllowed([EUserPermissions.ADMIN]);
  const canEdit = !!updateIssue && isAllowed([EUserPermissions.ADMIN, EUserPermissions.MEMBER]);
  // los estados y las personas son de cada proyecto: solo se ofrecen si todos son del mismo
  const singleProjectId = projectIds.length === 1 ? projectIds[0] : undefined;
  // plane archiva solo los terminados o cancelados
  const archivable = selected.filter((issue) => {
    const group = getStateById(issue.state_id)?.group;
    return !!group && ARCHIVABLE_STATE_GROUPS.includes(group);
  });

  const runForEachProject = async (action: TBulkAction, chosen: TIssue[]) => {
    await Promise.all(
      Object.entries(byProject(chosen)).map(([projectId, issueIds]) =>
        action(workspaceSlug.toString(), projectId, issueIds)
      )
    );
  };

  const showError = () =>
    setToast({
      type: "error",
      title: t("bulk_operations.toolbar.error_title"),
      message: t("bulk_operations.toolbar.error_message"),
    });

  const handleArchive = async () => {
    if (!archiveBulkIssues || archivable.length === 0) return;
    setIsWorking(true);
    try {
      await runForEachProject(archiveBulkIssues, archivable);
      const skipped = selected.length - archivable.length;
      setToast({
        type: "success",
        title: t("bulk_operations.toolbar.archived", { count: archivable.length }),
        message: skipped ? t("bulk_operations.toolbar.archive_skipped", { count: skipped }) : undefined,
      });
      selectionHelpers.handleClearSelection();
    } catch {
      showError();
    } finally {
      setIsWorking(false);
    }
  };

  // plane libre no trae el cambio en grupo, así que se guarda cada ticket como si se cambiara a mano
  const handleUpdate = async (data: Partial<TIssue>) => {
    if (!updateIssue) return;
    setIsWorking(true);
    try {
      await Promise.all(selected.map((issue) => updateIssue(issue.project_id, issue.id, data)));
      setToast({ type: "success", title: t("bulk_operations.toolbar.updated", { count: selected.length }) });
    } catch {
      showError();
    } finally {
      setIsWorking(false);
    }
  };

  const handleDelete = async () => {
    if (!removeBulkIssues) return;
    setIsWorking(true);
    try {
      await runForEachProject(removeBulkIssues, selected);
      setToast({ type: "success", title: t("bulk_operations.toolbar.deleted", { count: selected.length }) });
      setIsDeleteOpen(false);
      selectionHelpers.handleClearSelection();
    } catch {
      showError();
    } finally {
      setIsWorking(false);
    }
  };

  const archiveButton = (
    <Button
      variant="secondary"
      size="sm"
      stretch="auto"
      label={t("bulk_operations.toolbar.archive")}
      disabled={isWorking || archivable.length === 0}
      onClick={() => void handleArchive()}
    />
  );

  return (
    <div className={cn("sticky bottom-0 left-0 z-[2] grid h-20 place-items-center px-3.5", className)}>
      <div
        role="toolbar"
        aria-label={t("bulk_operations.toolbar.selected", { count: selected.length })}
        className="pointer-events-auto flex max-w-full flex-wrap items-center justify-center gap-3 rounded-lg border border-subtle bg-surface-1 px-4 py-2.5 shadow-raised-200"
      >
        <span className="text-body-sm-medium whitespace-nowrap text-primary" aria-live="polite">
          {t("bulk_operations.toolbar.selected", { count: selected.length })}
        </span>
        {canEdit && singleProjectId && (
          <StateSelect
            projectId={singleProjectId}
            value={null}
            onChange={(stateId) => void handleUpdate({ state_id: stateId })}
            variant="pill-md"
            placeholder={t("common.state")}
            disabled={isWorking}
          />
        )}
        {canEdit && (
          <PrioritySelect
            value={null}
            onChange={(priority: TIssuePriorities) => void handleUpdate({ priority })}
            variant="pill-md"
            placeholder={t("common.priority")}
            disabled={isWorking}
          />
        )}
        {canEdit && singleProjectId && (
          <MemberSelect
            projectId={singleProjectId}
            value={null}
            onChange={(memberId) => void handleUpdate({ assignee_ids: [memberId] })}
            variant="pill-md"
            placeholder={t("bulk_operations.toolbar.assign_to")}
            disabled={isWorking}
          />
        )}
        {canArchive &&
          (archivable.length === 0 ? (
            <Tooltip label={t("bulk_operations.toolbar.archive_not_closed")}>
              <span>{archiveButton}</span>
            </Tooltip>
          ) : (
            archiveButton
          ))}
        {canDelete && (
          <Button
            variant="danger"
            size="sm"
            stretch="auto"
            label={t("bulk_operations.toolbar.delete")}
            disabled={isWorking || selected.length === 0}
            onClick={() => setIsDeleteOpen(true)}
          />
        )}
        <Button
          variant="ghost"
          size="sm"
          stretch="auto"
          label={t("bulk_operations.toolbar.clear")}
          disabled={isWorking}
          onClick={selectionHelpers.handleClearSelection}
        />
      </div>
      <ConfirmDialog
        isOpen={isDeleteOpen}
        handleClose={() => setIsDeleteOpen(false)}
        handleSubmit={handleDelete}
        isSubmitting={isWorking}
        title={t("bulk_operations.toolbar.delete_title", { count: selected.length })}
        content={t("bulk_operations.toolbar.delete_message")}
        primaryButtonText={{
          default: t("bulk_operations.toolbar.delete"),
          loading: t("bulk_operations.toolbar.deleting"),
        }}
      />
    </div>
  );
});
