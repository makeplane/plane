// oxlint-disable no-shadow
/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React from "react";
import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
// components
import type { TIssueOperations } from "@/components/issues/issue-detail";
import { IssueParentSelect } from "@/components/issues/issue-detail/parent-select";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";

type TIssueParentSelect = {
  className?: string;
  disabled?: boolean;
  issueId: string;
  issueOperations: TIssueOperations;
  projectId: string;
  workspaceSlug: string;
};

export const IssueParentSelectRoot = observer(function IssueParentSelectRoot(props: TIssueParentSelect) {
  const { issueId, issueOperations, projectId, workspaceSlug } = props;
  const { t } = useTranslation();
  // store hooks
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const {
    removeSubIssue,
    subIssues: { setSubIssueHelpers, fetchSubIssues },
  } = useIssueDetail();

  // derived values
  const issue = getIssueById(issueId);
  const parentIssue = issue?.parent_id ? getIssueById(issue.parent_id) : undefined;

  const handleParentIssue = async (_issueId: string | null = null) => {
    // The old parent's cached list still holds this item, so it is refetched too
    const previousParentId = issue?.parent_id;
    const previousParentProjectId = (previousParentId && getIssueById(previousParentId)?.project_id) || projectId;
    try {
      await issueOperations.update(workspaceSlug, projectId, issueId, { parent_id: _issueId });
    } catch (_error) {
      console.error("something went wrong while fetching the issue");
      return;
    }
    // Each refresh runs on its own, so one failed fetch can't leave the other lists stale
    const refreshes: Promise<unknown>[] = [issueOperations.fetch(workspaceSlug, projectId, issueId, false)];
    if (_issueId) refreshes.push(fetchSubIssues(workspaceSlug, projectId, _issueId));
    if (previousParentId && previousParentId !== _issueId)
      refreshes.push(fetchSubIssues(workspaceSlug, previousParentProjectId, previousParentId));
    const results = await Promise.allSettled(refreshes);
    if (results.some((result) => result.status === "rejected"))
      console.error("something went wrong while fetching the issue");
  };

  const handleRemoveSubIssue = async (
    workspaceSlug: string,
    projectId: string,
    parentIssueId: string,
    issueId: string
  ) => {
    try {
      setSubIssueHelpers(parentIssueId, "issue_loader", issueId);
      await removeSubIssue(workspaceSlug, projectId, parentIssueId, issueId);
      await fetchSubIssues(workspaceSlug, projectId, parentIssueId);
      setSubIssueHelpers(parentIssueId, "issue_loader", issueId);
    } catch (_error) {
      setToast({
        type: "error",
        title: t("common.error.label"),
        message: t("common.something_went_wrong"),
      });
    }
  };

  const workItemLink = `/${workspaceSlug}/projects/${parentIssue?.project_id}/issues/${parentIssue?.id}`;

  if (!issue) return <></>;

  return (
    <IssueParentSelect
      {...props}
      handleParentIssue={handleParentIssue}
      handleRemoveSubIssue={handleRemoveSubIssue}
      workItemLink={workItemLink}
    />
  );
});
