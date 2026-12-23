/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { SWRConfig } from "swr";
import { beforeEach, describe, expect, it, vi } from "vitest";

const spies = vi.hoisted(() => ({ add: vi.fn(), remove: vi.fn(), toast: vi.fn(), listTeams: vi.fn() }));

// me and the owner are admins, sara is a member; ali and neda are not in the project
const PROJECT_ROLES: Record<string, number> = { me: 15, owner: 20, sara: 15 };

// the matrix is off here; the granted and refused cases are in project-members-capabilities.test.tsx
vi.mock("@/hooks/use-effective-capabilities", () => ({
  useProjectCapabilities: () => ({ isLoading: false, hasCapability: (_code: string, fallback: boolean) => fallback }),
}));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@plane/blocks/toast", () => ({ setToast: spies.toast }));
vi.mock("@/services/team.service", () => ({ teamService: { listTeams: spies.listTeams } }));
vi.mock("@/hooks/store/use-member", () => ({
  useMember: () => ({
    project: {
      getProjectMemberDetails: (id: string) =>
        PROJECT_ROLES[id] ? { member: { id }, original_role: PROJECT_ROLES[id] } : null,
      bulkAddMembersToProject: spies.add,
      removeMemberFromProject: spies.remove,
    },
    workspace: { getWorkspaceMemberDetails: (id: string) => ({ role: 15, member: { display_name: id } }) },
  }),
}));
vi.mock("@/hooks/store/user", () => ({
  useUser: () => ({ data: { id: "me" } }),
  useUserPermissions: () => ({ getProjectRoleByWorkspaceSlugAndProjectId: () => 15 }),
}));

import { AddTeamToProjectModal } from "./add-team-to-project-modal";

const onClose = vi.fn();

const open = async () => {
  render(
    <SWRConfig value={{ provider: () => new Map() }}>
      <AddTeamToProjectModal isOpen onClose={onClose} projectId="p1" workspaceSlug="acme" />
    </SWRConfig>
  );
  fireEvent.change(await screen.findByRole("combobox"), { target: { value: "t1" } });
};

const box = (name: string) => screen.getByRole("checkbox", { name }) as HTMLInputElement;

const amountOf = (name: string) => `${name}: project_settings.members.rate_required.amount`;
const waiverOf = (name: string) => `${name}: project_settings.members.rate_required.exempt`;

describe("AddTeamToProjectModal", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    spies.add.mockResolvedValue([]);
    spies.remove.mockResolvedValue(undefined);
    spies.listTeams.mockResolvedValue([
      { id: "t1", name: "Frontend", members: ["me", "owner", "sara", "ali", "neda"].map((id) => ({ member_id: id })) },
    ]);
  });

  it("ticks everyone and locks yourself and anyone with a higher role", async () => {
    await open();

    for (const name of ["me", "owner", "sara", "ali", "neda"]) expect(box(name).checked).toBe(true);
    expect(box("me").disabled).toBe(true);
    expect(box("owner").disabled).toBe(true);
    expect(box("sara").disabled).toBe(false);
    expect(screen.getByRole("button", { name: "Add 2 members" })).toBeTruthy();
  });

  it("adds the ticked newcomers and removes the unticked members", async () => {
    await open();
    fireEvent.click(box("sara"));
    fireEvent.click(box("neda"));
    fireEvent.click(screen.getByRole("button", { name: "Apply: add 1, remove 1" }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(spies.add).toHaveBeenCalledWith("acme", "p1", { members: [{ member_id: "ali", role: 15 }] });
    expect(spies.remove).toHaveBeenCalledWith("acme", "p1", "sara");
    expect(spies.remove).toHaveBeenCalledTimes(1);
  });

  it("offers to remove on its own, and nothing when there is nothing to change", async () => {
    await open();
    fireEvent.click(box("ali"));
    fireEvent.click(box("neda"));
    expect((screen.getByRole("button", { name: "No changes" }) as HTMLButtonElement).disabled).toBe(true);

    fireEvent.click(box("sara"));
    fireEvent.click(screen.getByRole("button", { name: "Remove 1 member" }));

    await waitFor(() => expect(spies.remove).toHaveBeenCalledWith("acme", "p1", "sara"));
    expect(spies.add).not.toHaveBeenCalled();
  });

  const refusal = { code: "MEMBER_RATE_REQUIRED", currency: "USD", member_ids: ["ali", "neda"] };

  it("asks about members without a rate, removes nobody yet, and sends the answers on the next try", async () => {
    spies.add.mockRejectedValueOnce({ ...refusal, can_set_rate: true });
    await open();
    fireEvent.click(box("sara"));
    const apply = () => fireEvent.click(screen.getByRole("button", { name: "Apply: add 2, remove 1" }));
    apply();

    fireEvent.change(await screen.findByRole("spinbutton", { name: amountOf("ali") }), { target: { value: "12" } });
    expect(spies.remove).not.toHaveBeenCalled();
    fireEvent.click(box(waiverOf("neda")));
    apply();

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(spies.add).toHaveBeenLastCalledWith("acme", "p1", {
      members: [
        { member_id: "ali", role: 15, rate_amount: "12" },
        { member_id: "neda", role: 15, rate_exempt: true },
      ],
    });
    expect(spies.remove).toHaveBeenCalledWith("acme", "p1", "sara");
  });

  it("offers only the waiver to someone who may not set pay", async () => {
    spies.add.mockRejectedValueOnce({ ...refusal, can_set_rate: false });
    await open();
    fireEvent.click(screen.getByRole("button", { name: "Add 2 members" }));

    expect(await screen.findByRole("checkbox", { name: waiverOf("ali") })).toBeTruthy();
    expect(screen.queryByRole("spinbutton")).toBeNull();
    expect(screen.getByText("project_settings.members.rate_required.admin_only")).toBeTruthy();
    expect(onClose).not.toHaveBeenCalled();
  });

  it("stays open and says what failed when a change is refused", async () => {
    spies.remove.mockRejectedValue({ error: "You cannot remove a user having role higher than you" });
    await open();
    fireEvent.click(box("sara"));
    fireEvent.click(screen.getByRole("button", { name: "Apply: add 2, remove 1" }));

    await waitFor(() =>
      expect(spies.toast).toHaveBeenCalledWith(
        expect.objectContaining({ type: "error", message: "You cannot remove a user having role higher than you" })
      )
    );
    expect(onClose).not.toHaveBeenCalled();
  });
});
