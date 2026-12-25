/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({ pathname: "/acme/" }));
vi.mock("react-router", () => ({
  Outlet: () => <p>page</p>,
  useParams: () => ({ workspaceSlug: "acme" }),
  useLocation: () => ({ pathname: state.pathname }),
}));
vi.mock("@/app/(all)/[workspaceSlug]/(projects)/_sidebar", () => ({ ProjectAppSidebar: () => <p>home menu</p> }));
vi.mock("@/app/(all)/[workspaceSlug]/(projects)/extended-project-sidebar", () => ({
  ExtendedProjectSidebar: () => null,
}));
vi.mock("@/components/power-k/projects-app-provider", () => ({ ProjectsAppPowerKProvider: () => null }));
vi.mock("@/components/sidebar/sidebar-toggle-button", () => ({ AppSidebarToggleButton: () => <p>toggle</p> }));
vi.mock("@/hooks/store/use-app-theme", () => ({ useAppTheme: () => ({ sidebarCollapsed: true }) }));
vi.mock("@/hooks/use-navigation-preferences", () => ({
  useProjectNavigationPreferences: () => ({ preferences: { navigationMode: "ACCORDION" } }),
}));

const { default: WorkspaceLayout } = await import("@/app/(all)/[workspaceSlug]/(projects)/layout");
const { ExtendedAppHeader } = await import("@/components/common/extended-app-header");

const screenAt = (pathname: string) => {
  state.pathname = pathname;
  return render(
    <>
      <WorkspaceLayout />
      <ExtendedAppHeader header="title" />
    </>
  );
};

describe("the chat area", () => {
  beforeEach(() => {
    state.pathname = "/acme/";
  });

  it.each(["/acme/chat/", "/acme/chat/c1"])("has no Home menu beside the chats at %s", (pathname) => {
    const view = screenAt(pathname);

    expect(view.queryByText("home menu")).toBeNull();
    expect(view.queryByText("toggle")).toBeNull();
    expect(view.getByText("page")).toBeTruthy();
  });

  it.each(["/acme/", "/acme/projects/p1/chat", "/acme/workspace-chat/"])("keeps the menu at %s", (pathname) => {
    const view = screenAt(pathname);

    expect(view.getByText("home menu")).toBeTruthy();
    expect(view.getByText("toggle")).toBeTruthy();
  });
});
