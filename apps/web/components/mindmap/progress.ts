/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { linkArcPoints } from "./layout";

/** Percent done for a module rollup; 0 when there is no rollup or no work items. Never stored on a node. */
export const progressPercent = (rollup: { completed_issues: number; total_issues: number } | undefined): number => {
  if (!rollup || !rollup.total_issues) return 0;
  return Math.round((100 * rollup.completed_issues) / rollup.total_issues);
};

/** Midpoint (t = 0.5) of the arc drawn by `linkArcPath`, where the label is placed. */
export const linkMidpoint = (
  from: { x: number; y: number },
  to: { x: number; y: number }
): { x: number; y: number } => {
  const { start, end, c1, c2 } = linkArcPoints(from, to);
  return {
    x: (start.x + 3 * c1.x + 3 * c2.x + end.x) / 8,
    y: (start.y + 3 * c1.y + 3 * c2.y + end.y) / 8,
  };
};
