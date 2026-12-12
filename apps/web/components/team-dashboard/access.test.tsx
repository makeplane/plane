/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({ role: 20, flags: {} as Record<string, boolean | undefined> }));

vi.mock("@/hooks/store/user", () => ({
  useUserPermissions: () => ({ allowPermissions: (access: number[]) => access.includes(state.role) }),
}));
vi.mock("@/components/home/home-tabs-access", () => ({
  useWorkspaceFeatureAccess: (_slug: string, code: string) => ({ isLoading: false, allowed: state.flags[code] }),
}));

import { useTeamDashboardAccess } from "./access";

const canSee = () => renderHook(() => useTeamDashboardAccess("acme")).result.current;

describe("useTeamDashboardAccess", () => {
  beforeEach(() => {
    state.role = 20;
    state.flags = { teams: true, team_dashboard: true };
  });

  it("is for workspace admins whose plan has both flags", () => {
    expect(canSee()).toBe(true);
  });

  it.each(["teams", "team_dashboard"])("is hidden while the %s flag is off or unknown", (code) => {
    state.flags[code] = false;
    expect(canSee()).toBe(false);
    state.flags[code] = undefined;
    expect(canSee()).toBe(false);
  });

  it("is hidden from members", () => {
    state.role = 15;
    expect(canSee()).toBe(false);
  });
});
