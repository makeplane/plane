/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({ role: 20, allowed: true as boolean | undefined, asked: [] as string[] }));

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
vi.mock("@/hooks/use-local-storage", () => ({ default: () => ({ setValue: () => {}, storedValue: true }) }));
vi.mock("@/hooks/use-navigation-preferences", () => ({
  usePersonalNavigationPreferences: () => ({ preferences: { items: {} } }),
  useWorkspaceNavigationPreferences: () => ({ preferences: { items: {} }, isWorkspaceItemPinned: () => false }),
}));
vi.mock("@/components/home/home-tabs-access", () => ({
  useWorkspaceFeatureAccess: (_slug: string, code: string) => {
    state.asked.push(code);
    return { isLoading: state.allowed === undefined, allowed: state.allowed };
  },
}));

import { SidebarMenuItems } from "./sidebar-menu-items";

const dashboardLink = () => screen.queryByRole("link", { name: "company_dashboard.menu" });

describe("SidebarMenuItems: company dashboard", () => {
  beforeEach(() => {
    state.role = 20;
    state.allowed = true;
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
