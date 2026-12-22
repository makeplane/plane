/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { EUserPermissions } from "@plane/constants";
import { toInvitationEmails } from "./use-workspace-invitation";

describe("toInvitationEmails", () => {
  it("sends the access level as the role and no job role when none is picked", () => {
    const payload = toInvitationEmails([{ email: "a@plane.so", role: EUserPermissions.MEMBER, workspace_role: null }]);

    expect(payload).toEqual([
      { email: "a@plane.so", role: EUserPermissions.MEMBER, default_project_manager: false, workspace_role: null },
    ]);
  });

  it("sends the chosen job role id alongside the access level", () => {
    const payload = toInvitationEmails([
      { email: "b@plane.so", role: EUserPermissions.ADMIN, workspace_role: "role-designer" },
    ]);

    expect(payload[0]).toMatchObject({ role: EUserPermissions.ADMIN, workspace_role: "role-designer" });
  });

  it("treats an empty job role choice as no job role", () => {
    const payload = toInvitationEmails([{ email: "c@plane.so", role: EUserPermissions.GUEST, workspace_role: "" }]);

    expect(payload[0].workspace_role).toBeNull();
  });

  it("keeps the manager choice as a member with the default project manager flag", () => {
    const payload = toInvitationEmails([{ email: "d@plane.so", role: EUserPermissions.MANAGER, workspace_role: null }]);

    expect(payload[0]).toMatchObject({ role: EUserPermissions.MEMBER, default_project_manager: true });
  });
});
