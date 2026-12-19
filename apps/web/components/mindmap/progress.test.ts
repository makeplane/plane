/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { linkMidpoint, progressPercent } from "./progress";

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

describe("linkMidpoint", () => {
  it("is the t=0.5 point of the arc between the two top anchors", () => {
    expect(linkMidpoint({ x: 0, y: 0 }, { x: 400, y: 100 })).toEqual({ x: 310, y: -23.5 });
  });

  it("handles a target to the left", () => {
    expect(linkMidpoint({ x: 0, y: 0 }, { x: -280, y: 0 })).toEqual({ x: -30, y: -36 });
  });

  it("includes the sideways sway for nodes in the same column", () => {
    expect(linkMidpoint({ x: 0, y: 0 }, { x: 0, y: 88 })).toEqual({ x: 170, y: -25 });
  });
});
