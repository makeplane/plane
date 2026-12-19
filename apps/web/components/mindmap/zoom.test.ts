/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { MAX_SCALE, MIN_SCALE, clampScale, wheelScale } from "./zoom";

describe("zoom", () => {
  it("clamps to the allowed range", () => {
    expect(clampScale(10)).toBe(MAX_SCALE);
    expect(clampScale(0.01)).toBe(MIN_SCALE);
    expect(clampScale(1)).toBe(1);
  });
  it("scroll up zooms in, scroll down zooms out, within limits", () => {
    expect(wheelScale(1, -100)).toBeCloseTo(1.1);
    expect(wheelScale(1, 100)).toBeCloseTo(1 / 1.1);
    expect(wheelScale(MAX_SCALE, -100)).toBe(MAX_SCALE);
    expect(wheelScale(MIN_SCALE, 100)).toBe(MIN_SCALE);
  });
});
