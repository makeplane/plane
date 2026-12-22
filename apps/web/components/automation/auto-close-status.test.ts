/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getEffectiveAutoCloseMonths } from "./auto-close-status";

describe("getEffectiveAutoCloseMonths", () => {
  it("a null period inherits the workspace period", () => {
    expect(getEffectiveAutoCloseMonths(null, 6)).toBe(6);
  });

  it("a null period with no workspace period is off", () => {
    expect(getEffectiveAutoCloseMonths(null, 0)).toBe(0);
  });

  it("an explicit zero stays off even when the workspace sets a period", () => {
    expect(getEffectiveAutoCloseMonths(0, 6)).toBe(0);
  });

  it("the project's own period wins over the workspace period", () => {
    expect(getEffectiveAutoCloseMonths(3, 6)).toBe(3);
  });

  it("a project whose details have not loaded counts as off", () => {
    expect(getEffectiveAutoCloseMonths(undefined, 6)).toBe(0);
  });
});
