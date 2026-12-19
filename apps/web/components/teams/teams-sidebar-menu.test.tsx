/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ pathname: "/acme/teams/roles/" }));
const access = vi.hoisted(() => ({ dashboard: false }));
const toggleSidebar = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/store/use-app-theme", () => ({ useAppTheme: () => ({ toggleSidebar }) }));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/components/team-dashboard/access", () => ({ useTeamDashboardAccess: () => access.dashboard }));

// The compat Link needs the router context; the menu only needs a plain anchor with the same href.
vi.mock("next/link", () => ({
  default: ({ href, children, onClick, ...rest }: React.ComponentProps<"a">) => (
    <a
      href={href}
      {...rest}
      onClick={(event) => {
        onClick?.(event);
        // the test page cannot navigate
        event.preventDefault();
      }}
    >
      {children}
    </a>
  ),
}));

vi.mock("next/navigation", () => ({
  useParams: () => ({ workspaceSlug: "acme" }),
  usePathname: () => nav.pathname,
}));

import { TeamsSidebarMenu } from "./teams-sidebar-menu";

const linkFor = (label: string) => screen.getByRole("link", { name: label });
// Compare whole class tokens: the inactive state has "hover:bg-layer-1-hover", which contains the active class as a substring.
const isHighlighted = (label: string) => linkFor(label).className.split(/\s+/).includes("bg-layer-1-hover");

describe("TeamsSidebarMenu", () => {
  beforeEach(() => {
    nav.pathname = "/acme/teams/roles/";
    access.dashboard = false;
    toggleSidebar.mockClear();
  });

  it.each([
    [375, 1],
    [1280, 0],
  ])("at %i px closes the sidebar %i time(s) after a sub-menu is picked", (width, times) => {
    vi.stubGlobal("innerWidth", width);
    render(<TeamsSidebarMenu />);

    fireEvent.click(linkFor("team_hub.members"));

    expect(toggleSidebar).toHaveBeenCalledTimes(times);
    vi.unstubAllGlobals();
  });

  it("puts Dashboard first for those who may see it", () => {
    access.dashboard = true;
    nav.pathname = "/acme/teams/dashboard/";
    render(<TeamsSidebarMenu />);

    const links = screen.getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual([
      "team_dashboard.menu",
      "team_hub.roles",
      "team_hub.members",
      "team_hub.teams",
    ]);
    expect(links[0].getAttribute("href")).toBe("/acme/teams/dashboard/");
    expect(isHighlighted("team_dashboard.menu")).toBe(true);
    expect(isHighlighted("team_hub.teams")).toBe(false);
  });

  it("lists the roles, members and teams tabs in that order with their workspace-scoped links", () => {
    render(<TeamsSidebarMenu />);

    expect(linkFor("team_hub.roles").getAttribute("href")).toBe("/acme/teams/roles/");
    expect(linkFor("team_hub.members").getAttribute("href")).toBe("/acme/teams/members/");
    expect(linkFor("team_hub.teams").getAttribute("href")).toBe("/acme/teams/teams/");

    const labels = screen.getAllByRole("link").map((link) => link.textContent);
    expect(labels).toEqual(["team_hub.roles", "team_hub.members", "team_hub.teams"]);
  });

  it("highlights only the sub-menu of the open page", () => {
    nav.pathname = "/acme/teams/members/";
    render(<TeamsSidebarMenu />);

    expect(isHighlighted("team_hub.members")).toBe(true);
    expect(isHighlighted("team_hub.roles")).toBe(false);
    expect(isHighlighted("team_hub.teams")).toBe(false);
  });
});
