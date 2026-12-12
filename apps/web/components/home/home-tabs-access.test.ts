/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { HOME_TABS_FLAG_CODE, isFeatureFlagAllowed } from "./home-tabs-access";

const row = (overrides: { has_access: boolean; is_enabled: boolean }) => ({
  code: HOME_TABS_FLAG_CODE,
  ...overrides,
});

describe("isFeatureFlagAllowed for the Home tabs flag", () => {
  it("allows the tabs when the flag row is missing (not gated)", () => {
    expect(isFeatureFlagAllowed([], HOME_TABS_FLAG_CODE)).toBe(true);
  });

  it("allows the tabs when the plan grants the flag and the workspace switched it on", () => {
    expect(isFeatureFlagAllowed([row({ has_access: true, is_enabled: true })], HOME_TABS_FLAG_CODE)).toBe(true);
  });

  it("hides the tabs when the plan does not grant the flag (off case)", () => {
    expect(isFeatureFlagAllowed([row({ has_access: false, is_enabled: true })], HOME_TABS_FLAG_CODE)).toBe(false);
  });

  it("hides the tabs when the workspace switched the flag off (off case)", () => {
    expect(isFeatureFlagAllowed([row({ has_access: true, is_enabled: false })], HOME_TABS_FLAG_CODE)).toBe(false);
  });

  it("ignores rows for other flags", () => {
    const other = { code: "analytic", has_access: false, is_enabled: false };
    expect(isFeatureFlagAllowed([other], HOME_TABS_FLAG_CODE)).toBe(true);
  });
});
