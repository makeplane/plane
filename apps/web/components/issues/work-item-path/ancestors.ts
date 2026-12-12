/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TIssue } from "@plane/types";

/**
 * Every loaded parent above a work item, top one first. `missingId` is the next parent that still
 * has to be loaded before the chain can continue.
 */
export const getWorkItemAncestors = (issueId: string, getIssueById: (id: string) => TIssue | undefined) => {
  const ancestors: TIssue[] = [];
  const seen = new Set([issueId]);
  let parentId = getIssueById(issueId)?.parent_id;
  while (parentId && !seen.has(parentId)) {
    const parent = getIssueById(parentId);
    if (!parent) return { ancestors, missingId: parentId };
    ancestors.unshift(parent);
    seen.add(parentId);
    parentId = parent.parent_id;
  }
  return { ancestors, missingId: undefined };
};
