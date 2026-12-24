/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createContext, useContext } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const spies = vi.hoisted(() => ({ invite: vi.fn(), plan: { hasManagerRole: true } }));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@plane/blocks/toast", () => ({ setToast: vi.fn() }));
vi.mock("@/hooks/store/use-workspace", () => ({ useWorkspace: () => ({ workspaces: { w: { slug: "acme" } } }) }));
vi.mock("@/components/home/home-tabs-access", () => ({
  useWorkspaceFeatureAccess: () => ({ allowed: spies.plan.hasManagerRole }),
}));
vi.mock("@/services/workspace.service", () => ({
  WorkspaceService: class {
    inviteWorkspace = spies.invite;
  },
}));
vi.mock("@/components/onboarding/steps/common", () => ({ CommonOnboardingHeader: () => null }));
vi.mock("@makeplane/propel/components/select", () => {
  const Choose = createContext<(value: number) => void>(() => {});
  return {
    Select: (props: { children: React.ReactNode; onValueChange: (value: number) => void }) => (
      <Choose.Provider value={props.onValueChange}>
        <div data-testid="role-select">{props.children}</div>
      </Choose.Provider>
    ),
    SelectContent: (props: { children: React.ReactNode }) => <>{props.children}</>,
    SelectList: (props: { children: React.ReactNode }) => <>{props.children}</>,
    SelectTrigger: () => null,
    SelectItem: (props: { value: number; label: string }) => {
      const choose = useContext(Choose);
      return (
        <button type="button" data-role-option onClick={() => choose(props.value)}>
          {props.label}
        </button>
      );
    },
  };
});

import { InviteTeamStep } from "./root";

const firstSelect = () => screen.getAllByTestId("role-select")[0];

const offered = () =>
  within(firstSelect())
    .getAllByRole("button")
    .map((option) => option.textContent);

const inviteAs = async (roleKey: string) => {
  fireEvent.change(screen.getAllByRole("textbox", { name: "email" })[0], { target: { value: "lead@plane.so" } });
  fireEvent.click(within(firstSelect()).getByRole("button", { name: `role_details.${roleKey}.title` }));
  const submit = screen.getByRole("button", { name: "onboarding.common.continue" }) as HTMLButtonElement;
  await waitFor(() => expect(submit.disabled).toBe(false));
  fireEvent.click(submit);
  await waitFor(() => expect(spies.invite).toHaveBeenCalled());
};

describe("inviting teammates during onboarding", () => {
  beforeEach(() => {
    spies.invite.mockReset().mockResolvedValue(undefined);
    spies.plan.hasManagerRole = true;
  });

  it("offers Manager between Member and Admin", () => {
    render(<InviteTeamStep handleStepChange={vi.fn()} />);

    expect(offered()).toEqual([
      "role_details.guest.title",
      "role_details.member.title",
      "role_details.manager.title",
      "role_details.admin.title",
    ]);
  });

  it("leaves Manager out when the plan has no manager role", () => {
    spies.plan.hasManagerRole = false;
    render(<InviteTeamStep handleStepChange={vi.fn()} />);

    expect(offered()).toEqual(["role_details.guest.title", "role_details.member.title", "role_details.admin.title"]);
  });

  it("invites a manager as a member who manages projects by default", async () => {
    render(<InviteTeamStep handleStepChange={vi.fn()} />);
    await inviteAs("manager");

    expect(spies.invite).toHaveBeenCalledWith("acme", {
      emails: [{ email: "lead@plane.so", role: 15, default_project_manager: true }],
    });
  });

  it("invites an admin as an admin", async () => {
    render(<InviteTeamStep handleStepChange={vi.fn()} />);
    await inviteAs("admin");

    expect(spies.invite).toHaveBeenCalledWith("acme", {
      emails: [{ email: "lead@plane.so", role: 20, default_project_manager: false }],
    });
  });
});
