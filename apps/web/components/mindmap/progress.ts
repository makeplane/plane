/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { NODE_HEIGHT, NODE_WIDTH } from "./layout";

/** Percent done for a module rollup; 0 when there is no rollup or no work items. Never stored on a node. */
export const progressPercent = (rollup: { completed_issues: number; total_issues: number } | undefined): number => {
  if (!rollup || !rollup.total_issues) return 0;
  return Math.round((100 * rollup.completed_issues) / rollup.total_issues);
};

/** Midpoint of the curve drawn by `linkPath` (same edge choice), where the label is placed. */
export const linkMidpoint = (
  from: { x: number; y: number },
  to: { x: number; y: number }
): { x: number; y: number } => {
  const forward = to.x >= from.x;
  const startX = forward ? from.x + NODE_WIDTH : from.x;
  const endX = forward ? to.x : to.x + NODE_WIDTH;
  return { x: (startX + endX) / 2, y: (from.y + to.y + NODE_HEIGHT) / 2 };
};
