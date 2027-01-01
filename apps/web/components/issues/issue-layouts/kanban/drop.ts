/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TIssueOrderByOptions } from "@plane/types";
import type { GroupDropLocation } from "../utils";

export function getKanbanDropDestination(
  source: GroupDropLocation,
  destination: GroupDropLocation,
  issueIds: string[],
  orderBy: TIssueOrderByOptions | undefined
) {
  if (!source.id) return;
  const sameColumn = source.columnId === destination.columnId;
  if (orderBy !== "sort_order") return sameColumn ? undefined : destination;

  // The shared sort handler inserts before an ID, or appends when there is none.
  const index = destination.id ? issueIds.indexOf(destination.id) : issueIds.length;
  if (index === -1) return;
  const insertAt = destination.canAddIssueBelow ? index + 1 : index;

  // Both slots touching the dragged card leave it in its original position.
  if (sameColumn && (issueIds[insertAt] === source.id || issueIds[insertAt - 1] === source.id)) return;

  return { ...destination, id: issueIds[insertAt], canAddIssueBelow: false };
}
