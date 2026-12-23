/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EUserPermissions } from "@plane/constants";

vi.mock("@/hooks/use-effective-capabilities", async (importOriginal) =>
  (await import("@/helpers/testing/capability-server")).capabilityHooks(await importOriginal())
);
vi.mock("@/hooks/store/user", async () => (await import("@/helpers/testing/capability-server")).userStoreHooks());
vi.mock("next/navigation", () => ({
  useParams: () => ({ workspaceSlug: "acme" }),
  usePathname: () => "/acme/settings/exports/",
}));
vi.mock("react-router", () => ({ useParams: () => ({ workspaceSlug: "acme" }), Outlet: () => <div>the page</div> }));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/components/auth-screens/not-authorized-view", () => ({
  NotAuthorizedView: () => <div>not authorized</div>,
}));
vi.mock("@/components/core/page-title", () => ({ PageHead: () => null }));
vi.mock("@/components/settings/content-wrapper", () => ({
  SettingsContentWrapper: (props: { children: React.ReactNode }) => <main>{props.children}</main>,
}));
vi.mock("@/components/settings/heading", () => ({
  SettingsHeading: (props: { control?: React.ReactNode }) => <div>{props.control}</div>,
}));
// teams
vi.mock("@/services/team.service", () => ({
  teamService: { listTeams: () => Promise.resolve([]), listRoles: () => Promise.resolve([]) },
}));
vi.mock("@/hooks/store/use-member", () => ({
  useMember: () => ({
    workspace: { workspaceMemberIds: [], getFilteredWorkspaceMemberIds: () => [], filtersStore: {} },
    getMemberIds: () => [],
    getUserDetails: () => undefined,
  }),
}));
vi.mock("@/components/project/dropdowns/filters/member-list", () => ({ MemberListFiltersDropdown: () => null }));
// exports and activity
vi.mock("@/components/exporter/guide", () => ({ ExportGuide: () => null }));
vi.mock("@/hooks/store/use-workspace", () => ({ useWorkspace: () => ({ currentWorkspace: { name: "Acme" } }) }));
vi.mock("@/app/(all)/[workspaceSlug]/(settings)/settings/(workspace)/exports/header", () => ({
  ExportsWorkspaceSettingsHeader: () => null,
}));
vi.mock("@/components/profile/activity/download-button", () => ({
  DownloadActivityButton: () => <button type="button">download</button>,
}));
vi.mock("@/components/profile/activity/workspace-activity-list", () => ({ WorkspaceActivityListPage: () => null }));
// invitations
vi.mock("@/components/workspace/members", () => ({ SendWorkspaceInvitationModal: () => null }));
vi.mock("@/components/workspace/settings/members-list", () => ({ WorkspaceMembersList: () => null }));
vi.mock("@/hooks/use-workspace-members-access", async () => {
  const { viewer } = await import("@/helpers/testing/capability-server");
  return {
    useWorkspaceMembersAccess: () => ({
      canPerformWorkspaceMemberActions: viewer.role >= 15,
      canPerformWorkspaceAdminActions: viewer.role === 20,
    }),
  };
});
// project header
vi.mock("@/hooks/store/use-command-palette", () => ({ useCommandPalette: () => ({}) }));
vi.mock("@/components/common/breadcrumb-link", () => ({ BreadcrumbLink: () => null }));
vi.mock("@/components/project/filters", () => ({ default: () => null }));
vi.mock("@/components/project/search-projects", () => ({ ProjectSearch: () => null }));
// settings menus
vi.mock("@/components/settings/sidebar/item", () => ({
  SettingsSidebarItem: (props: { label: string }) => <li>{props.label}</li>,
}));
vi.mock("@/components/settings/sidebar/section-heading", () => ({ SettingsSidebarSectionHeading: () => null }));
vi.mock("@/components/settings/mobile/nav", () => ({ SettingsMobileNav: () => null }));
vi.mock("@/components/settings/workspace/sidebar", () => ({ WorkspaceSettingsSidebarRoot: () => null }));

import ExportsPage from "@/app/(all)/[workspaceSlug]/(settings)/settings/(workspace)/exports/page";
import WorkspaceSettingLayout from "@/app/(all)/[workspaceSlug]/(settings)/settings/(workspace)/layout";
import { ProfileActivityView } from "@/components/profile/activity/view";
import { ProjectsBaseHeader } from "@/components/project/header";
import { ProjectSettingsSidebarItemCategories } from "@/components/settings/project/sidebar/item-categories";
import { WorkspaceSettingsSidebarItemCategories } from "@/components/settings/workspace/sidebar/item-categories";
import { TeamRolesRoot } from "@/components/teams/roles-root";
import { TeamTeamsRoot } from "@/components/teams/teams-root";
import { WorkspaceMembersSection } from "@/components/workspace/settings/members-section";
import { resetCapabilityDoubles, server, viewer } from "@/helpers/testing/capability-server";

const { ADMIN, MEMBER, GUEST } = EUserPermissions;
const text = (value: string) => screen.queryByText(value) !== null;
const button = (name: string) => screen.queryByRole("button", { name }) !== null;

beforeEach(resetCapabilityDoubles);

describe.each([
  ["teams", TeamTeamsRoot, "team_hub.new_team"],
  ["roles", TeamRolesRoot, "team_hub.new_role"],
] as const)("managing %s", (_name, Screen, heading) => {
  it("is open to a member the matrix grants it", () => {
    server.capabilities = { "team.manage": true };
    render(<Screen workspaceSlug="acme" />);
    expect(text(heading)).toBe(true);
  });

  it("is closed to an admin the matrix refuses", () => {
    viewer.role = ADMIN;
    server.capabilities = { "team.manage": false };
    render(<Screen workspaceSlug="acme" />);
    expect(text(heading)).toBe(false);
  });
});

describe("data export", () => {
  it("opens the export page to a guest the matrix grants it", () => {
    viewer.role = GUEST;
    server.capabilities = { "data.export": true };
    render(<ExportsPage />);
    expect(button("export")).toBe(true);
  });

  it("closes the export page to a member the matrix refuses", () => {
    server.capabilities = { "data.export": false };
    render(<ExportsPage />);
    expect(text("not authorized")).toBe(true);
  });

  it("guards the settings route the same way", () => {
    viewer.role = GUEST;
    server.capabilities = { "data.export": true };
    const props = { params: { workspaceSlug: "acme" } } as unknown as React.ComponentProps<
      typeof WorkspaceSettingLayout
    >;
    render(<WorkspaceSettingLayout {...props} />);
    expect(text("the page")).toBe(true);
  });

  it("offers the activity download only when allowed", () => {
    server.capabilities = { "data.export": false };
    const { unmount } = render(<ProfileActivityView />);
    expect(button("download")).toBe(false);
    unmount();
    viewer.role = GUEST;
    server.capabilities = { "data.export": true };
    render(<ProfileActivityView />);
    expect(button("download")).toBe(true);
  });

  it("lists exports in the settings menu only when allowed", () => {
    server.capabilities = { "data.export": false };
    render(<WorkspaceSettingsSidebarItemCategories />);
    expect(text("workspace_settings.settings.exports.title")).toBe(false);
  });
});

describe("project settings menu", () => {
  const listed = () => render(<ProjectSettingsSidebarItemCategories projectId="p1" />);

  it("lists the pages the matrix opens to a guest", () => {
    viewer.role = GUEST;
    server.capabilities = { "label.manage": true, "state.manage": true, "estimate.manage": true };
    listed();
    expect(text("common.labels")).toBe(true);
    expect(text("common.states")).toBe(true);
    expect(text("project_settings.estimates.sidebar_label")).toBe(true);
  });

  it("hides estimates from an admin the matrix refuses, and keeps readable pages", () => {
    viewer.role = ADMIN;
    server.capabilities = { "label.manage": false, "estimate.manage": false };
    listed();
    expect(text("common.labels")).toBe(true);
    expect(text("project_settings.estimates.sidebar_label")).toBe(false);
  });
});

describe("inviting to the workspace", () => {
  const offered = () => {
    render(<WorkspaceMembersSection workspaceSlug="acme" />);
    return button("workspace_settings.settings.members.add_member");
  };

  it("is offered to a member the matrix grants it", () => {
    server.capabilities = { "workspace.invite": true };
    expect(offered()).toBe(true);
  });

  it("is hidden from an admin the matrix refuses", () => {
    viewer.role = ADMIN;
    server.capabilities = { "workspace.invite": false };
    expect(offered()).toBe(false);
  });

  it("is never offered to a workspace guest", () => {
    viewer.role = GUEST;
    server.capabilities = { "workspace.invite": true };
    expect(offered()).toBe(false);
  });

  it("is as before while the matrix is off", () => {
    server.enabled = false;
    viewer.role = MEMBER;
    server.capabilities = { "workspace.invite": true };
    expect(offered()).toBe(false);
  });
});

describe("creating a project from the project list", () => {
  const offered = () => {
    render(<ProjectsBaseHeader />);
    return button("workspace_projects.create.label");
  };

  it("is offered to a guest the matrix grants it", () => {
    viewer.role = GUEST;
    server.capabilities = { "project.create": true };
    expect(offered()).toBe(true);
  });

  it("is hidden from a member the matrix refuses", () => {
    server.capabilities = { "project.create": false };
    expect(offered()).toBe(false);
  });
});
