/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { progressPercent } from "./progress";

describe("progressPercent", () => {
  it("is 0 when there is no rollup or no work items", () => {
    expect(progressPercent(undefined)).toBe(0);
    expect(progressPercent({ completed_issues: 0, total_issues: 0 })).toBe(0);
  });
  it("rounds completed over total", () => {
    expect(progressPercent({ completed_issues: 1, total_issues: 3 })).toBe(33);
    expect(progressPercent({ completed_issues: 2, total_issues: 3 })).toBe(67);
    expect(progressPercent({ completed_issues: 4, total_issues: 4 })).toBe(100);
  });
});
