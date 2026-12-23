/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { analyticsTabKeys, isAnalyticsEntryShown } from "./analytics-access";

describe("analytics parts a plan leaves open", () => {
  it("keeps both tabs with the charts", () => {
    expect(analyticsTabKeys(true)).toEqual(["overview", "work-items"]);
  });

  it("keeps only the overview, which holds the task report, without the charts (off case)", () => {
    expect(analyticsTabKeys(false)).toEqual(["overview"]);
  });

  it("hides the menu entry only when neither the charts nor the task report is allowed", () => {
    expect(isAnalyticsEntryShown(false, false)).toBe(false);
    expect(isAnalyticsEntryShown(true, false)).toBe(true);
    expect(isAnalyticsEntryShown(false, true)).toBe(true);
  });

  it("keeps the menu entry while the plan is still loading", () => {
    expect(isAnalyticsEntryShown(undefined, undefined)).toBe(true);
  });
});
