/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EUserPermissions } from "@plane/constants";

const access = vi.hoisted(() => ({ dashboard: true as boolean | undefined, chat: true }));

vi.mock("@/hooks/store/use-chat", () => ({
  useChat: () => ({ projectConversation: () => ({ id: "c1" }), unreadOf: () => 5 }),
}));
vi.mock("@/hooks/use-workspace-feature-flag", () => ({
  useWorkspaceFeatureFlag: () => () => access.chat,
}));
vi.mock("@/components/project/dashboard/access", () => ({
  useProjectDashboardAccess: () => access.dashboard,
}));

import { getTabUrl } from "./tab-navigation-utils";
import { useNavigationItems } from "./use-navigation-items";

const guestOnly = (roles: readonly unknown[]) => roles.includes(EUserPermissions.GUEST);

const items = () =>
  renderHook(() => useNavigationItems({ workspaceSlug: "acme", projectId: "p1", allowPermissions: guestOnly })).result
    .current;

describe("useNavigationItems", () => {
  beforeEach(() => {
    access.dashboard = true;
    access.chat = true;
  });

  it("puts the dashboard first, for a guest too", () => {
    expect(items()[0]).toMatchObject({ key: "dashboard", href: "/acme/projects/p1/dashboard" });
  });

  it.each([false, undefined])("has no dashboard entry when access is %s", (dashboard) => {
    access.dashboard = dashboard;

    expect(items().map((item) => item.key)).not.toContain("dashboard");
  });

  it("sends a dashboard default tab to the dashboard", () => {
    expect(getTabUrl("acme", "p1", "dashboard")).toBe("/acme/projects/p1/dashboard");
  });

  it("offers the project's chat with its unread count, for a guest too", () => {
    expect(items().find((item) => item.key === "chat")).toMatchObject({
      i18n_key: "chat.project_chat",
      href: "/acme/projects/p1/chat",
      badge: 5,
    });
    expect(getTabUrl("acme", "p1", "chat")).toBe("/acme/projects/p1/chat");
  });

  it("has no chat entry when the plan does not include it", () => {
    access.chat = false;

    expect(items().map((item) => item.key)).not.toContain("chat");
  });
});
