/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EUserPermissions } from "@plane/constants";

const mockUser = vi.hoisted(() => ({
  workspaceUserInfo: null as object | null,
  role: 0 as number,
}));

// The hook asks for the permission levels it needs; grant a level when the user's role reaches it.
vi.mock("@/hooks/store/user", () => ({
  useUserPermissions: () => ({
    workspaceUserInfo: mockUser.workspaceUserInfo,
    allowPermissions: (roles: EUserPermissions[]) => roles.some((role) => role === mockUser.role),
  }),
}));

import { useWorkspaceMembersAccess } from "./use-workspace-members-access";

describe("useWorkspaceMembersAccess", () => {
  beforeEach(() => {
    mockUser.workspaceUserInfo = { id: "me" };
    mockUser.role = EUserPermissions.MEMBER;
  });

  it("refuses guests the members list", () => {
    mockUser.role = EUserPermissions.GUEST;

    const { result } = renderHook(() => useWorkspaceMembersAccess());

    expect(result.current.isBlocked).toBe(true);
    expect(result.current.canPerformWorkspaceAdminActions).toBe(false);
  });

  it("lets members view the list but not invite", () => {
    const { result } = renderHook(() => useWorkspaceMembersAccess());

    expect(result.current.isBlocked).toBe(false);
    expect(result.current.canPerformWorkspaceMemberActions).toBe(true);
    expect(result.current.canPerformWorkspaceAdminActions).toBe(false);
  });

  it("lets admins view the list and invite", () => {
    mockUser.role = EUserPermissions.ADMIN;

    const { result } = renderHook(() => useWorkspaceMembersAccess());

    expect(result.current.isBlocked).toBe(false);
    expect(result.current.canPerformWorkspaceAdminActions).toBe(true);
  });

  it("does not block before the workspace user info has loaded", () => {
    mockUser.workspaceUserInfo = null;
    mockUser.role = EUserPermissions.GUEST;

    const { result } = renderHook(() => useWorkspaceMembersAccess());

    expect(result.current.isBlocked).toBe(false);
  });
});
