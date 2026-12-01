/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "react-router";
import { ARCHIVABLE_STATE_GROUPS, EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Button } from "@plane/propel/button";
import { ArchiveIcon, TrashIcon } from "@plane/propel/icons";
import { setToast, TOAST_TYPE } from "@plane/propel/toast";
import { Tooltip } from "@plane/propel/tooltip";
import { AlertModalCore } from "@plane/ui";
import { useIssues } from "@/hooks/store/use-issues";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserPermissions } from "@/hooks/store/user";
import { useIssueStoreType } from "@/hooks/use-issue-layout-store";
import { useRefreshParentStats } from "./use-refresh-parent-stats";

type TLifecycleAction = "archive" | "delete";

type Props = {
  issueIds: string[];
  disabled: boolean;
  onBusyChange: (isBusy: boolean) => void;
  onDone: () => void;
};

// Upstream's bulk archive endpoint rejects the whole request with this message when one work item
// is not in a Completed or Cancelled state.
const INVALID_ARCHIVE_STATE_GROUP = "INVALID_ARCHIVE_STATE_GROUP";

/**
 * Archive and delete buttons of the bulk actions bar. They call upstream's bulk endpoints through the
 * store's `archiveBulkIssues` and `removeBulkIssues`, which take the work items out of the list once
 * the API has answered. Archiving is for project admins and members (Completed or Cancelled work
 * items only), deleting for project admins, as the endpoints require.
 */
export const BulkLifecycleActions = observer(function BulkLifecycleActions(props: Props) {
  const { issueIds, disabled, onBusyChange, onDone } = props;
  const { workspaceSlug, projectId } = useParams();
  const { t } = useTranslation();
  // store hooks
  const storeType = useIssueStoreType();
  const { issues, issueMap } = useIssues(storeType);
  const { getStateById } = useProjectState();
  const { allowPermissions } = useUserPermissions();
  const refreshParentStats = useRefreshParentStats();
  // states
  const [pendingAction, setPendingAction] = useState<TLifecycleAction | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (!workspaceSlug || !projectId) return null;

  const canArchive = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug,
    projectId
  );
  const canDelete = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  if (!canArchive && !canDelete) return null;

  const isEverySelectedArchivable = issueIds.every((issueId) => {
    const stateGroup = getStateById(issueMap[issueId]?.state_id)?.group;
    return !!stateGroup && ARCHIVABLE_STATE_GROUPS.includes(stateGroup);
  });
  const count = issueIds.length;

  const closeModal = () => {
    if (!isSubmitting) setPendingAction(null);
  };

  const submit = async () => {
    if (!pendingAction || count === 0) return;
    setIsSubmitting(true);
    onBusyChange(true);
    const ids = [...issueIds];
    try {
      if (pendingAction === "archive") {
        await issues.archiveBulkIssues?.(workspaceSlug, projectId, ids);
        // archived work items leave the cycle or module progress
        refreshParentStats();
      } else {
        await issues.removeBulkIssues(workspaceSlug, projectId, ids);
      }
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: t(`bulk_operations.lifecycle.${pendingAction}.success_title`),
        message: t(`bulk_operations.lifecycle.${pendingAction}.success_message`, { count: ids.length }),
      });
      setPendingAction(null);
      onDone();
    } catch (error) {
      const { error_message: errorMessage } = (error ?? {}) as { error_message?: string };
      const isStateError = pendingAction === "archive" && errorMessage === INVALID_ARCHIVE_STATE_GROUP;
      setToast({
        type: TOAST_TYPE.ERROR,
        title: isStateError
          ? t("bulk_operations.error_details.invalid_archive_state_group.title")
          : t(`bulk_operations.lifecycle.${pendingAction}.error_title`),
        message: isStateError
          ? t("bulk_operations.error_details.invalid_archive_state_group.message")
          : t(`bulk_operations.lifecycle.${pendingAction}.error_message`),
      });
    } finally {
      setIsSubmitting(false);
      onBusyChange(false);
    }
  };

  return (
    <div className="flex items-center gap-2">
      {canArchive && issues.archiveBulkIssues && (
        <Tooltip
          tooltipContent={t("bulk_operations.lifecycle.archive.not_archivable")}
          disabled={isEverySelectedArchivable}
        >
          {/* a disabled button gets no pointer events: the wrapper keeps the tooltip working */}
          <span>
            <Button
              variant="secondary"
              size="sm"
              prependIcon={<ArchiveIcon />}
              disabled={disabled || !isEverySelectedArchivable}
              onClick={() => setPendingAction("archive")}
            >
              {t("common.archive")}
            </Button>
          </span>
        </Tooltip>
      )}
      {canDelete && (
        <Button
          variant="error-outline"
          size="sm"
          prependIcon={<TrashIcon />}
          disabled={disabled}
          onClick={() => setPendingAction("delete")}
        >
          {t("common.delete")}
        </Button>
      )}
      <AlertModalCore
        isOpen={pendingAction !== null}
        variant={pendingAction === "archive" ? "primary" : "danger"}
        title={pendingAction ? t(`bulk_operations.lifecycle.${pendingAction}.modal_title`, { count }) : ""}
        content={pendingAction ? t(`bulk_operations.lifecycle.${pendingAction}.modal_message`, { count }) : ""}
        primaryButtonText={
          pendingAction === "archive"
            ? { default: t("common.archive"), loading: t("common.archiving") }
            : { default: t("common.delete"), loading: t("common.deleting") }
        }
        secondaryButtonText={t("common.cancel")}
        isSubmitting={isSubmitting}
        handleClose={closeModal}
        handleSubmit={() => void submit()}
      />
    </div>
  );
});
