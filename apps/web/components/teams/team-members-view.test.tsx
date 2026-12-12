/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const access = vi.hoisted(() => ({ isBlocked: false }));

vi.mock("@/hooks/use-workspace-members-access", () => ({
  useWorkspaceMembersAccess: () => access,
}));
vi.mock("@/components/auth-screens/not-authorized-view", () => ({
  NotAuthorizedView: () => <div>NOT_AUTHORIZED</div>,
}));
vi.mock("@/components/core/page-title", () => ({
  PageHead: () => null,
}));
vi.mock("@/components/workspace/settings/members-section", () => ({
  WorkspaceMembersSection: ({ workspaceSlug }: { workspaceSlug: string }) => <div>MEMBERS_FOR_{workspaceSlug}</div>,
}));

import { TeamMembersView } from "./team-members-view";

describe("TeamMembersView", () => {
  beforeEach(() => {
    access.isBlocked = false;
  });

  it("shows the workspace members list to users who may view it", () => {
    render(<TeamMembersView workspaceSlug="acme" />);

    expect(screen.getByText("MEMBERS_FOR_acme")).toBeTruthy();
    expect(screen.queryByText("NOT_AUTHORIZED")).toBeNull();
  });

  it("shows the not-authorized view instead of the list when access is blocked", () => {
    access.isBlocked = true;

    render(<TeamMembersView workspaceSlug="acme" />);

    expect(screen.getByText("NOT_AUTHORIZED")).toBeTruthy();
    expect(screen.queryByText("MEMBERS_FOR_acme")).toBeNull();
  });
});
