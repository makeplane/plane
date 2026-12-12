// oxlint-disable no-shadow
/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import type { EditorRefApi } from "@plane/editor";
import { EFileAssetType } from "@plane/types";
import type { TNameDescriptionLoader } from "@plane/types";
// components
import { DescriptionVersionsRoot } from "@/components/core/description-versions";
import { DescriptionInput } from "@/components/editor/rich-text/description-input";
import { IssueDetailExtraSections } from "@/components/issues/extra-sections/detail-sections";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useMember } from "@/hooks/store/use-member";
import { useUser } from "@/hooks/store/user";
import useReloadConfirmations from "@/hooks/use-reload-confirmation";
// plane web components
import { IssueTypeSwitcher } from "@/components/issues/issue-type-switcher";
import { IssueTimeTracking } from "@/components/time-tracking/issue-time-tracking";
// plane web hooks
// services
import { WorkItemVersionService } from "@/services/issue";
// local components
import type { TIssueOperations } from "../issue-detail";
import { DescriptionOverflow } from "../issue-detail/description-overflow";
import { IssueDetailMetaRow } from "../issue-detail/detail-meta-row";
import { IssueParentDetail } from "../issue-detail/parent";
import { WorkItemHigherAncestors } from "@/components/issues/work-item-path/higher-ancestors";
import { WorkItemBlockedBy } from "@/components/issues/work-item-blockers/blocked-by";
import { IssueReaction } from "../issue-detail/reactions";
import { IssueTitleInput } from "../title-input";
// services init
const workItemVersionService = new WorkItemVersionService();

type Props = {
  editorRef: React.RefObject<EditorRefApi | null>;
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  issueOperations: TIssueOperations;
  disabled: boolean;
  titleDisabled?: boolean;
  isArchived: boolean;
  isSubmitting: TNameDescriptionLoader;
  setIsSubmitting: (value: TNameDescriptionLoader) => void;
};

export const PeekOverviewIssueDetails = observer(function PeekOverviewIssueDetails(props: Props) {
  const {
    editorRef,
    workspaceSlug,
    issueId,
    issueOperations,
    disabled,
    titleDisabled = false,
    isArchived,
    isSubmitting,
    setIsSubmitting,
  } = props;
  // translation
  const { t } = useTranslation();
  // store hooks
  const { data: currentUser } = useUser();
  const {
    issue: { getIssueById },
  } = useIssueDetail();

  const { getUserDetails } = useMember();
  // reload confirmation
  const { setShowAlert } = useReloadConfirmations(isSubmitting === "submitting");

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    if (isSubmitting === "submitted") {
      setShowAlert(false);
      timer = setTimeout(() => setIsSubmitting("saved"), 2000);
    } else if (isSubmitting === "submitting") {
      setShowAlert(true);
    }
    return () => clearTimeout(timer);
  }, [isSubmitting, setShowAlert, setIsSubmitting]);

  // derived values
  const issue = issueId ? getIssueById(issueId) : undefined;

  if (!issue || !issue.project_id) return <></>;

  const issueDescription =
    issue.description_html !== undefined || issue.description_html !== null
      ? issue.description_html != ""
        ? issue.description_html
        : "<p></p>"
      : undefined;

  return (
    <div className="space-y-4">
      <IssueTimeTracking
        workspaceSlug={workspaceSlug}
        projectId={issue.project_id}
        issueId={issueId}
        disabled={disabled || isArchived}
        leading={
          <div className="flex min-h-6 min-w-0 flex-wrap items-center gap-1.5 text-body-xs-medium">
            {issue.parent_id && (
              <>
                <WorkItemHigherAncestors workspaceSlug={workspaceSlug} issueId={issueId} />
                <IssueParentDetail
                  workspaceSlug={workspaceSlug}
                  projectId={issue.project_id}
                  issueId={issueId}
                  issue={issue}
                  issueOperations={issueOperations}
                />
                <span className="text-tertiary" aria-hidden>
                  /
                </span>
              </>
            )}
            <IssueTypeSwitcher issueId={issueId} disabled={isArchived || disabled} />
          </div>
        }
      />

      <WorkItemBlockedBy issueId={issueId} />
      <IssueTitleInput
        workspaceSlug={workspaceSlug}
        projectId={issue.project_id}
        issueId={issue.id}
        isSubmitting={isSubmitting}
        setIsSubmitting={(value) => setIsSubmitting(value)}
        issueOperations={issueOperations}
        disabled={disabled || isArchived || titleDisabled}
        value={issue.name}
        containerClassName="-ml-3 [&_textarea]:block [&_textarea]:px-3 [&_textarea]:text-h4-semibold"
        readOnlyClassName="text-h4-semibold"
      />

      <IssueDetailMetaRow
        workspaceSlug={workspaceSlug}
        projectId={issue.project_id}
        issueId={issueId}
        issueOperations={issueOperations}
        disabled={disabled || isArchived}
      />

      <h3 className="text-body-xs-medium text-secondary">{t("description")}</h3>

      <DescriptionOverflow>
        <DescriptionInput
          issueSequenceId={issue.sequence_id}
          containerClassName="-ml-3 border-none"
          disabled={disabled || isArchived}
          editorRef={editorRef}
          entityId={issue.id}
          fileAssetType={EFileAssetType.ISSUE_DESCRIPTION}
          initialValue={issueDescription}
          key={issue.id}
          onSubmit={async (value, isMigrationUpdate) => {
            if (!issue.id || !issue.project_id) return;
            await issueOperations.update(workspaceSlug, issue.project_id, issue.id, {
              description_html: value.description_html,
              ...(isMigrationUpdate ? { skip_activity: "true" } : {}),
            });
          }}
          setIsSubmitting={(value) => setIsSubmitting(value)}
          projectId={issue.project_id}
          workspaceSlug={workspaceSlug}
        />
      </DescriptionOverflow>

      <IssueDetailExtraSections
        issue={issue}
        workspaceSlug={workspaceSlug}
        disabled={disabled || isArchived}
        containerClassName="-ml-3 border-none"
        issueOperations={issueOperations}
        setIsSubmitting={(value) => setIsSubmitting(value)}
      />

      <div className="flex items-center justify-between gap-2">
        {currentUser && (
          <IssueReaction
            workspaceSlug={workspaceSlug}
            projectId={issue.project_id}
            issueId={issueId}
            currentUser={currentUser}
            disabled={isArchived}
            className="mt-0 shrink-0"
          />
        )}
        {!disabled && (
          <DescriptionVersionsRoot
            className="shrink-0"
            entityInformation={{
              createdAt: issue.created_at ? new Date(issue.created_at) : new Date(),
              createdByDisplayName: getUserDetails(issue.created_by ?? "")?.display_name ?? "",
              id: issueId,
              isRestoreDisabled: disabled || isArchived,
            }}
            fetchHandlers={{
              listDescriptionVersions: (issueId) =>
                workItemVersionService.listDescriptionVersions(
                  workspaceSlug,
                  issue.project_id?.toString() ?? "",
                  issueId
                ),
              retrieveDescriptionVersion: (issueId, versionId) =>
                workItemVersionService.retrieveDescriptionVersion(
                  workspaceSlug,
                  issue.project_id?.toString() ?? "",
                  issueId,
                  versionId
                ),
            }}
            handleRestore={(descriptionHTML) => editorRef.current?.setEditorValue(descriptionHTML, true)}
            projectId={issue.project_id}
            workspaceSlug={workspaceSlug}
          />
        )}
      </div>
    </div>
  );
});
