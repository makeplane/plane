/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ISearchIssueResponse, TIssueRelationTypes } from "@plane/types";

export type TPendingIssueRelation = {
  relationType: TIssueRelationTypes;
  issue: Pick<ISearchIssueResponse, "id" | "name" | "project__identifier" | "sequence_id">;
};

// Match the detail picker: a work item can only be selected once, regardless of relation type.
export function addPendingIssueRelations(
  current: TPendingIssueRelation[],
  relationType: TIssueRelationTypes,
  issues: TPendingIssueRelation["issue"][]
): TPendingIssueRelation[] {
  const selectedIds = new Set(current.map(({ issue }) => issue.id));
  const next = [...current];
  for (const issue of issues) {
    if (selectedIds.has(issue.id)) continue;
    selectedIds.add(issue.id);
    next.push({ relationType, issue });
  }
  return next;
}

/** Save each type independently so a rejected request never turns creation into a failure. */
export async function savePendingIssueRelations(
  relations: TPendingIssueRelation[],
  createRelations: (relationType: TIssueRelationTypes, issueIds: string[]) => Promise<{ id: string }[]>
): Promise<TPendingIssueRelation[]> {
  const relationTypes = [...new Set(relations.map(({ relationType }) => relationType))];
  const results = await Promise.all(
    relationTypes.map(async (relationType) => {
      const selected = relations.filter((relation) => relation.relationType === relationType);
      try {
        const saved = await createRelations(
          relationType,
          selected.map(({ issue }) => issue.id)
        );
        const savedIds = new Set(saved.map(({ id }) => id));
        // The API can omit work items that were deleted since they were selected.
        return selected.filter(({ issue }) => !savedIds.has(issue.id));
      } catch {
        return selected;
      }
    })
  );
  return results.flat();
}
