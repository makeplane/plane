/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({
  template: "modern" as string,
  role: 20,
  dashboardAllowed: true as boolean | undefined,
  teamDashboard: false,
}));
const captured = vi.hoisted(() => ({ labels: [] as string[], hrefs: {} as Record<string, string | undefined> }));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("next/navigation", () => ({
  useParams: () => ({ workspaceSlug: "acme" }),
}));
vi.mock("@/hooks/use-platform-template", () => ({
  usePlatformTemplate: () => state.template,
}));
vi.mock("@/hooks/store/user", () => ({
  useUserPermissions: () => ({ allowPermissions: (access: number[]) => access.includes(state.role) }),
}));
vi.mock("@/components/home/home-tabs-access", () => ({
  useWorkspaceFeatureAccess: () => ({ isLoading: false, allowed: state.dashboardAllowed }),
}));
vi.mock("@/components/team-dashboard/access", () => ({ useTeamDashboardAccess: () => state.teamDashboard }));
vi.mock("@/hooks/use-workspace-paths", () => ({
  useWorkspacePaths: () => ({
    isProjectsPath: true,
    isNotificationsPath: false,
    isProjectsHubPath: false,
    isWorkSpacesHubPath: false,
    isTeamsHubPath: false,
  }),
}));

import { withDockItems } from "./app-rail-hoc";

function Wrapped(props: { dockItems: { label: string; href?: string; shouldRender: boolean }[] }) {
  const rendered = props.dockItems.filter((item) => item.shouldRender);
  captured.labels = rendered.map((item) => item.label);
  captured.hrefs = Object.fromEntries(rendered.map((item) => [item.label, item.href]));
  return null;
}

const Rail = withDockItems(Wrapped);

describe("withDockItems", () => {
  beforeEach(() => {
    state.template = "modern";
    state.role = 20;
    state.dashboardAllowed = true;
    state.teamDashboard = false;
    captured.labels = [];
    captured.hrefs = {};
  });

  it("opens Teams on its dashboard for those who may see it, and on Roles for everyone else", () => {
    render(<Rail />);
    expect(captured.hrefs["sidebar.teams"]).toBe("/acme/teams/roles/");

    state.teamDashboard = true;
    render(<Rail />);
    expect(captured.hrefs["sidebar.teams"]).toBe("/acme/teams/dashboard/");
  });

  it("opens the company dashboard from Work Spaces for an admin whose plan includes it", () => {
    render(<Rail />);

    expect(captured.hrefs["sidebar.work_spaces"]).toBe("/acme/dashboard/");
  });

  it("opens the Views list from Work Spaces when the dashboard is not in the plan", () => {
    state.dashboardAllowed = false;
    render(<Rail />);

    expect(captured.hrefs["sidebar.work_spaces"]).toBe("/acme/workspace-views/");
  });

  it("opens the Views list from Work Spaces for a member, even when the plan includes the dashboard", () => {
    state.role = 15;
    render(<Rail />);

    expect(captured.hrefs["sidebar.work_spaces"]).toBe("/acme/workspace-views/");
  });

  it("opens the Views list until the flags load, so the link does not flash", () => {
    state.dashboardAllowed = undefined;
    render(<Rail />);

    expect(captured.hrefs["sidebar.work_spaces"]).toBe("/acme/workspace-views/");
  });

  it("lists Teams above Projects in the modern rail", () => {
    render(<Rail />);

    expect(captured.labels).toEqual(["sidebar.home", "sidebar.work_spaces", "sidebar.teams", "sidebar.projects"]);
  });

  it("keeps the single Projects item on the other templates", () => {
    state.template = "classic";

    render(<Rail />);

    expect(captured.labels).toEqual(["sidebar.projects"]);
  });
});
