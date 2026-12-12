/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { projectRoleForWorkspaceMember, teamChanges } from "./team-members-to-add";

const GUEST = 5;
const MEMBER = 15;
const ADMIN = 20;

const inProject = (id: string) => id === "in" || id === "out";

describe("teamChanges", () => {
  it("adds the ticked members who are not in the project and removes the unticked ones who are", () => {
    expect(teamChanges(["in", "out", "new", "skipped"], inProject, new Set(["out", "skipped"]))).toEqual({
      toAdd: ["new"],
      toRemove: ["out"],
    });
  });

  it("counts a member once even when the team lists them twice", () => {
    expect(teamChanges(["new", "new", "out", "out"], inProject, new Set(["out"]))).toEqual({
      toAdd: ["new"],
      toRemove: ["out"],
    });
  });

  it("changes nothing when every ticked member is already in the project", () => {
    expect(teamChanges(["in"], inProject, new Set())).toEqual({ toAdd: [], toRemove: [] });
  });
});

describe("projectRoleForWorkspaceMember", () => {
  it("uses the workspace role when the person adding them can grant it", () => {
    expect(projectRoleForWorkspaceMember(MEMBER, ADMIN)).toBe(MEMBER);
  });

  it("caps the role at the adding person's project role", () => {
    expect(projectRoleForWorkspaceMember(ADMIN, MEMBER)).toBe(MEMBER);
    expect(projectRoleForWorkspaceMember(ADMIN, GUEST)).toBe(GUEST);
  });
});
