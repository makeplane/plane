/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/** Percent done for a module rollup; 0 when there is no rollup or no work items. Never stored on a node. */
export const progressPercent = (rollup: { completed_issues: number; total_issues: number } | undefined): number => {
  if (!rollup || !rollup.total_issues) return 0;
  return Math.round((100 * rollup.completed_issues) / rollup.total_issues);
};
