/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
// plane imports
import { generateWorkItemLink } from "@plane/utils";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useProject } from "@/hooks/store/use-project";
// local imports
import { getWorkItemAncestors } from "./ancestors";

/** The parents above a work item with what a crumb needs, loading the ones the page does not have. */
export const useWorkItemAncestors = (workspaceSlug: string | undefined, issueId: string | undefined) => {
  const {
    issue: { getIssueById, fetchAncestor },
  } = useIssueDetail();
  const { getProjectIdentifierById } = useProject();

  const { ancestors, missingId } = issueId
    ? getWorkItemAncestors(issueId, getIssueById)
    : { ancestors: [], missingId: undefined };
  // a parent belongs to the same project as its sub-items
  const projectId = issueId ? getIssueById(issueId)?.project_id : undefined;

  useEffect(() => {
    if (!workspaceSlug || !projectId || !missingId) return;
    // a parent the user cannot open ends the chain there
    void fetchAncestor(workspaceSlug, projectId, missingId)?.catch(() => undefined);
  }, [workspaceSlug, projectId, missingId, fetchAncestor]);

  return ancestors.map((ancestor) => {
    const identifier = getProjectIdentifierById(ancestor.project_id);
    return {
      id: ancestor.id,
      name: ancestor.name,
      label: `${identifier}-${ancestor.sequence_id}`,
      href: generateWorkItemLink({
        workspaceSlug,
        projectId: ancestor.project_id,
        issueId: ancestor.id,
        projectIdentifier: identifier,
        sequenceId: ancestor.sequence_id,
        isEpic: ancestor.is_epic,
      }),
    };
  });
};
