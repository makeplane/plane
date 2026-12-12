/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { EUserPermissions } from "@plane/constants";
import { hasProjectRole } from "@/store/user/has-project-role";
import { getProjectManagerAccess, restrictCancelled } from "./project-manager-access.helpers";

const { ADMIN, MANAGER, MEMBER, GUEST } = EUserPermissions;

describe("hasProjectRole", () => {
  it("lets a manager wherever a member may go", () => {
    expect(hasProjectRole([ADMIN, MEMBER], MANAGER)).toBe(true);
    expect(hasProjectRole([ADMIN, MEMBER, GUEST], MANAGER)).toBe(true);
  });

  it("keeps a manager out of what is the admin's alone", () => {
    expect(hasProjectRole([ADMIN], MANAGER)).toBe(false);
  });

  it("leaves the other roles as they were", () => {
    expect(hasProjectRole([ADMIN, MEMBER], MEMBER)).toBe(true);
    expect(hasProjectRole([ADMIN, MEMBER], GUEST)).toBe(false);
    expect(hasProjectRole([ADMIN, MANAGER], MEMBER)).toBe(false);
    expect(hasProjectRole([ADMIN], undefined)).toBe(false);
  });
});

describe("getProjectManagerAccess", () => {
  it("reserves deleting, cancelling and estimating for managers and admins", () => {
    expect(getProjectManagerAccess(true, ADMIN)).toEqual({ isRoleEnabled: true, canManage: true, isManager: true });
    expect(getProjectManagerAccess(true, MANAGER)).toEqual({ isRoleEnabled: true, canManage: true, isManager: true });
    expect(getProjectManagerAccess(true, MEMBER)).toEqual({ isRoleEnabled: true, canManage: false, isManager: false });
  });

  it("restores the old rules when the plan does not have the role", () => {
    expect(getProjectManagerAccess(false, MEMBER)).toEqual({ isRoleEnabled: false, canManage: true, isManager: false });
    expect(getProjectManagerAccess(false, MANAGER)).toEqual({
      isRoleEnabled: false,
      canManage: true,
      isManager: false,
    });
    expect(getProjectManagerAccess(false, ADMIN)).toEqual({ isRoleEnabled: false, canManage: true, isManager: true });
  });

  it("holds back until the flags have loaded", () => {
    expect(getProjectManagerAccess(undefined, MEMBER).canManage).toBe(false);
    expect(getProjectManagerAccess(undefined, MANAGER).canManage).toBe(true);
  });
});

const options = ["todo", "done", "cancelled"];
const isCancelled = (option: string) => option === "cancelled";

describe("restrictCancelled", () => {
  it("offers everything to whoever may cancel", () => {
    expect(restrictCancelled(options, isCancelled, "todo", true)).toEqual(options);
  });

  it("leaves cancelling out for everyone else", () => {
    expect(restrictCancelled(options, isCancelled, "todo", false)).toEqual(["todo", "done"]);
    expect(restrictCancelled(options, isCancelled, undefined, false)).toEqual(["todo", "done"]);
  });

  it("does not let them bring back something cancelled", () => {
    expect(restrictCancelled(options, isCancelled, "cancelled", false)).toEqual(["cancelled"]);
  });
});
