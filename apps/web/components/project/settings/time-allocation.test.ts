/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { TIME_ALLOCATION_OPTIONS } from "./time-allocation";

describe("TIME_ALLOCATION_OPTIONS", () => {
  it("offers 0% to 100% in steps of 10", () => {
    expect(TIME_ALLOCATION_OPTIONS).toEqual([0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]);
  });
});
