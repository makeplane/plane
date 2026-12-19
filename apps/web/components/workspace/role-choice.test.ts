/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { fromRoleChoice, toRoleChoice, workspaceRoleChoices } from "./role-choice";

const [ADMIN, MANAGER, MEMBER, GUEST] = [20, 18, 15, 5];
const keys = (choices: { key: number }[]) => choices.map((choice) => choice.key);

describe("workspaceRoleChoices", () => {
  it("offers Manager to a workspace admin", () => {
    expect(workspaceRoleChoices(ADMIN, true).map((choice) => choice.label)).toEqual([
      "Guest",
      "Member",
      "Manager",
      "Admin",
    ]);
  });

  it("does not let a member hand out Manager", () => {
    expect(keys(workspaceRoleChoices(MEMBER, true))).toEqual([GUEST, MEMBER]);
  });

  it("leaves Manager out when the plan lacks the role", () => {
    expect(keys(workspaceRoleChoices(ADMIN, false))).toEqual([GUEST, MEMBER, ADMIN]);
  });
});

describe("a role choice and what is stored", () => {
  it("stores Manager as a member who is a manager by default", () => {
    expect(fromRoleChoice(MANAGER)).toEqual({ role: MEMBER, default_project_manager: true });
    expect(fromRoleChoice(ADMIN)).toEqual({ role: ADMIN, default_project_manager: false });
  });

  it("reads such a member back as Manager", () => {
    expect(toRoleChoice({ role: MEMBER, default_project_manager: true }, true)).toBe(MANAGER);
    expect(toRoleChoice({ role: MEMBER }, true)).toBe(MEMBER);
  });

  it("shows the workspace role once it is no longer a member's, or the plan lacks the role", () => {
    expect(toRoleChoice({ role: GUEST, default_project_manager: true }, true)).toBe(GUEST);
    expect(toRoleChoice({ role: MEMBER, default_project_manager: true }, false)).toBe(MEMBER);
  });
});
