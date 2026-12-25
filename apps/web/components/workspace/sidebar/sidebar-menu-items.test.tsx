/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({
  role: 20,
  allowed: true as boolean | undefined,
  homeTabs: true as boolean | undefined,
  asked: [] as string[],
  chat: {
    totalUnread: 0,
    workspaceConversation: undefined as { id: string } | undefined,
    unreadOf: (_id?: string): number => 0,
  },
}));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("next/navigation", () => ({
  useParams: () => ({ workspaceSlug: "acme" }),
  usePathname: () => "/acme/",
}));
vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));
vi.mock("@/hooks/store/user", () => ({
  useUser: () => ({ data: { id: "u1" } }),
  useUserPermissions: () => ({ allowPermissions: (access: number[]) => access.includes(state.role) }),
}));
vi.mock("@/hooks/store/use-app-theme", () => ({ useAppTheme: () => ({ toggleSidebar: () => {} }) }));
vi.mock("@/hooks/store/use-chat", () => ({ useChat: () => state.chat }));
vi.mock("@/hooks/use-local-storage", () => ({ default: () => ({ setValue: () => {}, storedValue: true }) }));
vi.mock("@/hooks/use-navigation-preferences", () => ({
  usePersonalNavigationPreferences: () => ({ preferences: { items: { your_work: { enabled: true, sort_order: 1 } } } }),
  useWorkspaceNavigationPreferences: () => ({ preferences: { items: {} }, isWorkspaceItemPinned: () => false }),
}));
vi.mock("@/components/home/home-tabs-access", () => ({
  hasYourWorkMenuItem: (homeTabsAllowed: boolean | undefined) => homeTabsAllowed === false,
  useHomeTabsAccess: () => ({ isLoading: state.homeTabs === undefined, allowed: state.homeTabs }),
  useWorkspaceFeatureAccess: (_slug: string, code: string) => {
    state.asked.push(code);
    return { isLoading: state.allowed === undefined, allowed: state.allowed };
  },
}));
vi.mock("@/hooks/use-can-invite-to-workspace", () => ({ useCanInviteToWorkspace: () => true }));

import { SidebarMenuItems } from "./sidebar-menu-items";

const dashboardLink = () => screen.queryByRole("link", { name: "company_dashboard.menu" });

describe("SidebarMenuItems: company dashboard", () => {
  beforeEach(() => {
    state.role = 20;
    state.allowed = true;
    state.homeTabs = true;
    state.asked = [];
  });

  it("is the first item of the Workspace group, before Projects, for a workspace admin", () => {
    render(<SidebarMenuItems showStatic={false} />);

    expect(dashboardLink()?.getAttribute("href")).toBe("/acme/dashboard/");
    const names = screen.getAllByRole("link").map((link) => link.textContent);
    expect(names.indexOf("company_dashboard.menu")).toBeLessThan(names.indexOf("projects"));
    expect(state.asked).toContain("company_dashboard");
  });

  it("is not among the Home links", () => {
    render(<SidebarMenuItems showWorkspace={false} />);

    expect(dashboardLink()).toBeNull();
  });

  it("is hidden from members", () => {
    state.role = 15;

    render(<SidebarMenuItems showStatic={false} />);

    expect(dashboardLink()).toBeNull();
  });

  it.each([false, undefined])("is hidden while the flag is %s", (allowed) => {
    state.allowed = allowed;

    render(<SidebarMenuItems showStatic={false} />);

    expect(dashboardLink()).toBeNull();
  });
});

describe("SidebarMenuItems: Your work", () => {
  const yourWorkLink = () => screen.queryByRole("link", { name: "your_work" });

  beforeEach(() => {
    state.role = 20;
    state.homeTabs = true;
  });

  it("is gone where the Home page has the My work tab", () => {
    render(<SidebarMenuItems showWorkspace={false} />);

    expect(yourWorkLink()).toBeNull();
  });

  it("stays where the workspace has no Home tabs", () => {
    state.homeTabs = false;

    render(<SidebarMenuItems showWorkspace={false} />);

    expect(yourWorkLink()?.getAttribute("href")).toBe("/acme/profile/u1");
  });
});

describe("SidebarMenuItems: My work items", () => {
  const myWorkItemsLink = () => screen.queryByRole("link", { name: "home.tabs.my_issues" });

  beforeEach(() => {
    state.role = 20;
    state.homeTabs = true;
  });

  it("is a menu item of its own, no longer a tab of the Home page", () => {
    render(<SidebarMenuItems showWorkspace={false} />);

    expect(myWorkItemsLink()?.getAttribute("href")).toBe("/acme/my-work-items/");
  });

  it("is hidden from guests", () => {
    state.role = 5;

    render(<SidebarMenuItems showWorkspace={false} />);

    expect(myWorkItemsLink()).toBeNull();
  });

  it.each([false, undefined])("is hidden while the Home tabs flag is %s", (flag) => {
    state.homeTabs = flag;

    render(<SidebarMenuItems showWorkspace={false} />);

    expect(myWorkItemsLink()).toBeNull();
  });
});

describe("SidebarMenuItems: chat", () => {
  const chatLink = () => screen.queryByRole("link", { name: /^chat\.menu/ });
  const workspaceChatLink = () => screen.queryByRole("link", { name: /^chat\.workspace_chat/ });

  beforeEach(() => {
    state.role = 20;
    state.allowed = true;
    state.homeTabs = true;
    state.chat = {
      totalUnread: 3,
      workspaceConversation: { id: "c1" },
      unreadOf: (id?: string) => (id === "c1" ? 2 : 0),
    };
  });

  it("leaves Chat to the main menu and keeps the Workspace chat item with its own unread", () => {
    render(<SidebarMenuItems />);

    expect(chatLink()).toBeNull();
    expect(workspaceChatLink()?.getAttribute("href")).toBe("/acme/workspace-chat/");
    expect(workspaceChatLink()?.textContent).toContain("2");
  });

  it("puts Workspace chat at the end of the Workspace group", () => {
    render(<SidebarMenuItems showStatic={false} showActions />);

    const names = screen.getAllByRole("link").map((link) => link.textContent);
    expect(names.at(-2)).toBe("project_settings.members.invite_members.title");
    expect(names.at(-1)).toContain("chat.workspace_chat");
  });

  it.each([false, undefined])("has no Workspace chat while the flag is %s", (allowed) => {
    state.allowed = allowed;

    render(<SidebarMenuItems />);

    expect(workspaceChatLink()).toBeNull();
  });
});
