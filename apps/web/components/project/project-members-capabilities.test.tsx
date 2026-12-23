/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, renderHook, screen } from "@testing-library/react";
import { SWRConfig } from "swr";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EUserPermissions } from "@plane/constants";

const spies = vi.hoisted(() => ({ add: vi.fn(), listTeams: vi.fn() }));
// the workspace roles of the people who could be added
const WORKSPACE_ROLES: Record<string, number> = vi.hoisted(() => ({ boss: 20, ali: 15 }));

vi.mock("@/hooks/use-effective-capabilities", async (importOriginal) =>
  (await import("@/helpers/testing/capability-server")).capabilityHooks(await importOriginal())
);
vi.mock("@/hooks/store/user", async () => (await import("@/helpers/testing/capability-server")).userStoreHooks());
vi.mock("@/components/project/use-project-manager-access", async () =>
  (await import("@/helpers/testing/capability-server")).projectManagerAccessHooks()
);
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "acme", projectId: "p1" }) }));
vi.mock("next/link", () => ({ default: (props: { children: React.ReactNode }) => <span>{props.children}</span> }));
vi.mock("@/hooks/store/use-member", () => ({
  useMember: () => ({
    filters: {},
    project: {
      projectMemberIds: [],
      getProjectMemberIds: () => [],
      fetchProjectMembers: vi.fn(),
      getFilteredProjectMemberDetails: () => null,
      getProjectMemberDetails: () => null,
      bulkAddMembersToProject: spies.add,
      removeMemberFromProject: vi.fn(),
      filters: { getFilters: () => undefined, updateFilters: vi.fn() },
    },
    workspace: {
      workspaceMemberIds: Object.keys(WORKSPACE_ROLES),
      getWorkspaceMemberDetails: (id: string) => ({ role: WORKSPACE_ROLES[id], member: { id, display_name: id } }),
    },
  }),
}));
vi.mock("@/components/dropdowns/member/member-select", () => ({
  MemberSelect: (props: { memberIds: string[]; onChange: (id: string) => void }) => (
    <div>
      {props.memberIds.map((id) => (
        <button key={id} type="button" onClick={() => props.onChange(id)}>
          pick {id}
        </button>
      ))}
    </div>
  ),
}));
vi.mock("@plane/blocks/select", () => ({
  Select: (props: { getValues: () => { key: number }[] }) => (
    <div data-testid="roles">
      {props
        .getValues()
        .map((option) => option.key)
        .join(",")}
    </div>
  ),
}));
vi.mock("@/services/team.service", () => ({ teamService: { listTeams: spies.listTeams } }));
vi.mock("@/components/home/home-tabs-access", () => ({ useWorkspaceFeatureAccess: () => ({ allowed: false }) }));
vi.mock("@/components/project/dropdowns/filters/member-list", () => ({ MemberListFiltersDropdown: () => null }));
vi.mock("@/components/project/member-list-item", () => ({ ProjectMemberListItem: () => null }));
vi.mock("@/components/ui/loader/settings/members", () => ({ MembersSettingsLoader: () => null }));

import { AddTeamToProjectModal } from "@/components/project/add-team-to-project-modal";
import { ProjectMemberList } from "@/components/project/member-list";
import { SendProjectInvitationModal } from "@/components/project/send-project-invitation-modal";
import { useProjectColumns } from "@/components/projects/settings/useProjectColumns";
import { resetCapabilityDoubles, server, viewer } from "@/helpers/testing/capability-server";

const { ADMIN, MANAGER, MEMBER, GUEST } = EUserPermissions;

beforeEach(() => {
  resetCapabilityDoubles();
  vi.clearAllMocks();
});

describe("add member buttons", () => {
  const open = () => {
    // the dialogs behind the buttons stay closed
    render(<ProjectMemberList projectId="p1" workspaceSlug="acme" />);
    return {
      add: screen.queryByRole("button", { name: "add_member" }),
      team: screen.queryByRole("button", { name: "Add team" }),
    };
  };

  it("are offered to a member the matrix grants member management", () => {
    server.capabilities = { "project.members.manage": true };
    const buttons = open();
    expect(buttons.add).not.toBeNull();
    expect(buttons.team).not.toBeNull();
  });

  it("are hidden from an admin the matrix refuses", () => {
    viewer.role = ADMIN;
    server.capabilities = { "project.members.manage": false };
    expect(open().add).toBeNull();
  });

  it("are never offered to a guest, who has no role below their own", () => {
    viewer.role = GUEST;
    server.capabilities = { "project.members.manage": true };
    expect(open().add).toBeNull();
  });
});

describe("remove member menu", () => {
  const menuFor = (targetRole: number, targetId = "other") => {
    const { result } = renderHook(() => useProjectColumns({ projectId: "p1", workspaceSlug: "acme" }));
    const row = { original_role: targetRole, member: { id: targetId, display_name: targetId } };
    const { unmount } = render(<>{result.current.columns[0].tdRender(row as never)}</>);
    const isOffered = screen.queryByRole("button", { name: "aria_labels.common.more_actions" }) !== null;
    unmount();
    return isOffered;
  };

  it("lets a granted manager remove only roles below their own", () => {
    viewer.role = MANAGER;
    server.capabilities = { "project.members.manage": true };
    expect(menuFor(MEMBER)).toBe(true);
    expect(menuFor(MANAGER)).toBe(false);
    expect(menuFor(ADMIN)).toBe(false);
  });

  it("offers a refused manager nothing but leaving", () => {
    viewer.role = MANAGER;
    server.capabilities = { "project.members.manage": false };
    expect(menuFor(MEMBER)).toBe(false);
    expect(menuFor(MANAGER, "me")).toBe(true);
  });

  it("is as before while the matrix is off", () => {
    server.enabled = false;
    viewer.role = ADMIN;
    expect(menuFor(ADMIN)).toBe(true);
    viewer.role = MANAGER;
    expect(menuFor(MEMBER)).toBe(false);
  });
});

describe("invitation roles", () => {
  const open = () =>
    render(<SendProjectInvitationModal isOpen onClose={vi.fn()} projectId="p1" workspaceSlug="acme" />);
  const offered = () => screen.getByTestId("roles").textContent?.split(",").map(Number);

  it("are only those below a granted member's own", () => {
    server.capabilities = { "project.members.manage": true };
    open();
    expect(offered()).toEqual([GUEST]);
    // a workspace admin cannot take a lower role, so is not on the list
    expect(screen.queryByRole("button", { name: "pick boss" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "pick ali" }));
    expect(offered()).toEqual([GUEST]);
  });

  it("include their own for an admin", () => {
    viewer.role = ADMIN;
    server.capabilities = { "project.members.manage": true };
    open();
    expect(offered()).toContain(ADMIN);
    expect(screen.queryByRole("button", { name: "pick boss" })).not.toBeNull();
  });
});

describe("adding a team", () => {
  const open = async () => {
    spies.add.mockResolvedValue([]);
    spies.listTeams.mockResolvedValue([
      { id: "t1", name: "Frontend", members: ["boss", "ali"].map((id) => ({ member_id: id })) },
    ]);
    render(
      <SWRConfig value={{ provider: () => new Map() }}>
        <AddTeamToProjectModal isOpen onClose={vi.fn()} projectId="p1" workspaceSlug="acme" />
      </SWRConfig>
    );
    fireEvent.change(await screen.findByRole("combobox"), { target: { value: "t1" } });
  };

  it("adds newcomers below a granted member's own role and leaves workspace admins out", async () => {
    server.capabilities = { "project.members.manage": true };
    await open();
    expect((screen.getByRole("checkbox", { name: "boss" }) as HTMLInputElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Add 1 member" }));
    expect(spies.add).toHaveBeenCalledWith("acme", "p1", { members: [{ member_id: "ali", role: GUEST }] });
  });
});
