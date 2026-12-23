/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { EUserPermissions } from "@plane/constants";
import type { TAccessAnswer } from "@/hooks/use-effective-capabilities";
import {
  canDeleteTimeLog,
  canDeleteIntakeItem,
  canRemoveProjectMember,
  intakeDecision,
  isAssignableProjectRole,
  maxAssignableProjectRole,
} from "./capability-rules";

const { ADMIN, MANAGER, MEMBER, GUEST } = EUserPermissions;

const on = (capabilities: Record<string, boolean>): TAccessAnswer => ({ enabled: true, capabilities });
const off: TAccessAnswer = { enabled: false, capabilities: { "intake.decide": true, "time_log.edit_others": false } };

describe("intake decisions", () => {
  it("stay shown and refused with a message while the matrix is off", () => {
    expect(intakeDecision(off, { isManager: false, isCreator: false })).toEqual({
      isShown: true,
      isPermitted: false,
    });
    expect(intakeDecision(off, { isManager: true, isCreator: false })).toEqual({ isShown: true, isPermitted: true });
  });

  it("are offered to a manager the matrix allows and hidden from one it refuses", () => {
    const manager = { isManager: true, isCreator: false };
    expect(intakeDecision(on({ "intake.decide": true }), manager)).toEqual({ isShown: true, isPermitted: true });
    expect(intakeDecision(on({ "intake.decide": false }), manager)).toEqual({ isShown: false, isPermitted: false });
  });

  // the server also asks for a manager or the creator, so a grant alone does not open them
  it("reach a granted member only on their own request", () => {
    const granted = on({ "intake.decide": true });
    expect(intakeDecision(granted, { isManager: false, isCreator: true }).isShown).toBe(true);
    expect(intakeDecision(granted, { isManager: false, isCreator: false }).isShown).toBe(false);
  });
});

describe("deleting an intake request", () => {
  it("is as before while the matrix is off", () => {
    expect(canDeleteIntakeItem(off, { isManager: false, isCreator: true })).toBe(true);
    expect(canDeleteIntakeItem(off, { isManager: false, isCreator: false })).toBe(false);
  });

  it("follows withdraw-own for the creator", () => {
    const creator = { isManager: false, isCreator: true };
    expect(canDeleteIntakeItem(on({ "intake.decide": false, "intake.withdraw_own": true }), creator)).toBe(true);
    expect(canDeleteIntakeItem(on({ "intake.decide": false, "intake.withdraw_own": false }), creator)).toBe(false);
  });

  it("follows intake.decide for someone else's request", () => {
    const other = { isManager: false, isCreator: false };
    expect(canDeleteIntakeItem(on({ "intake.decide": true }), other)).toBe(true);
    expect(canDeleteIntakeItem(on({ "intake.decide": false, "intake.withdraw_own": true }), other)).toBe(false);
  });
});

describe("deleting a time log", () => {
  it("is as before while the matrix is off", () => {
    expect(canDeleteTimeLog(off, false)).toBe(true);
  });

  it("follows time_log.edit_others for someone else's log", () => {
    expect(canDeleteTimeLog(on({ "time_log.edit_others": true }), false)).toBe(true);
    expect(canDeleteTimeLog(on({ "time_log.edit_others": false }), false)).toBe(false);
  });

  it("is always open for your own log", () => {
    expect(canDeleteTimeLog(on({ "time_log.edit_others": false }), true)).toBe(true);
  });
});

describe("project roles someone may hand out", () => {
  it("are anything up to admin for an admin", () => {
    expect(maxAssignableProjectRole(ADMIN, true)).toBe(ADMIN);
  });

  it("are strictly below their own for anyone else", () => {
    expect(isAssignableProjectRole(MEMBER, MANAGER, true)).toBe(true);
    expect(isAssignableProjectRole(MANAGER, MANAGER, true)).toBe(false);
    expect(isAssignableProjectRole(GUEST, MEMBER, true)).toBe(true);
    expect(isAssignableProjectRole(MEMBER, MEMBER, true)).toBe(false);
  });

  it("treat a manager as a member while the plan lacks the role", () => {
    expect(isAssignableProjectRole(MEMBER, MANAGER, false)).toBe(false);
    expect(isAssignableProjectRole(GUEST, MANAGER, false)).toBe(true);
  });

  it("are none for a guest or an unknown role", () => {
    expect(maxAssignableProjectRole(GUEST, true)).toBeUndefined();
    expect(maxAssignableProjectRole(undefined, true)).toBeUndefined();
  });
});

describe("removing a project member", () => {
  const rule = { ownRole: MEMBER, targetRole: GUEST, isManagerRoleEnabled: true };

  it("is allowed below your own role when the capability is granted", () => {
    expect(canRemoveProjectMember(true, rule)).toBe(true);
  });

  it("is refused without the capability", () => {
    expect(canRemoveProjectMember(false, rule)).toBe(false);
  });

  it("is refused at or above your own role", () => {
    expect(canRemoveProjectMember(true, { ...rule, targetRole: MEMBER })).toBe(false);
    expect(canRemoveProjectMember(true, { ...rule, targetRole: ADMIN })).toBe(false);
  });

  it("stays open to an admin for any role", () => {
    expect(canRemoveProjectMember(true, { ...rule, ownRole: ADMIN, targetRole: ADMIN })).toBe(true);
  });
});
