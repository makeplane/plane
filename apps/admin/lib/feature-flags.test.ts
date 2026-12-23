/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { isOnByDefault, planFlagState } from "./feature-flags";

// a flag that is "not active" is one every workspace has by default
const DEFAULT_ON = { is_active: false };
const DEFAULT_OFF = { is_active: true };

describe("default and plan feature flags", () => {
  it("reads the system default off the flag", () => {
    expect(isOnByDefault(DEFAULT_ON)).toBe(true);
    expect(isOnByDefault(DEFAULT_OFF)).toBe(false);
  });

  it("shows a plan that says nothing the system default", () => {
    expect(planFlagState(DEFAULT_ON, undefined)).toEqual({ enabled: true, fromDefault: true });
    expect(planFlagState(DEFAULT_OFF, undefined)).toEqual({ enabled: false, fromDefault: true });
  });

  it("lets the plan win over the default either way", () => {
    expect(planFlagState(DEFAULT_ON, { is_enabled: false })).toEqual({ enabled: false, fromDefault: false });
    expect(planFlagState(DEFAULT_OFF, { is_enabled: true })).toEqual({ enabled: true, fromDefault: false });
  });
});
