/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({ isMember: true, embedded: [] as (string | undefined)[] }));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "acme" }) }));
vi.mock("swr", () => ({ default: () => ({ data: { user_data: { first_name: "Me" } } }) }));
vi.mock("@/services/user.service", () => ({
  UserService: class {
    getUserProfileProjectsSegregation() {}
  },
}));
vi.mock("@/hooks/store/use-router-params", () => ({
  useRouterParams: () => ({ setEmbeddedUserId: (userId: string | undefined) => state.embedded.push(userId) }),
}));
vi.mock("@/hooks/store/user", () => ({
  useUser: () => ({ data: { id: "me" } }),
  useUserPermissions: () => ({ allowPermissions: () => state.isMember }),
}));

import { useProfileUser } from "@/components/profile/profile-user-context";

vi.mock("@/components/profile/overview/view", () => ({
  ProfileOverviewView: () => {
    const { userId, openSection } = useProfileUser();
    return (
      <div data-testid="overview" data-user={userId}>
        <button type="button" onClick={() => openSection?.("assigned")}>
          go assigned
        </button>
      </div>
    );
  },
}));
vi.mock("@/components/profile/activity/view", () => ({
  ProfileActivityView: () => <div data-testid="activity" />,
}));
vi.mock("@/components/profile/profile-issues", () => ({
  ProfileIssuesPage: (props: { type: string; userId?: string }) => (
    <div data-testid="issues" data-type={props.type} data-user={props.userId} />
  ),
}));
vi.mock("@/components/profile/profile-issues-filter", () => ({
  ProfileIssuesFilter: () => <div data-testid="filter" />,
}));
vi.mock("@/components/profile/sidebar", () => ({ ProfileSidebar: () => <aside data-testid="profile-sidebar" /> }));

import { HomeMyWork } from "./home-my-work";

describe("the Home My work tab", () => {
  beforeEach(() => {
    state.isMember = true;
    state.embedded = [];
  });

  it("tells the work item stores whose work it shows, and lets go of it when it leaves", () => {
    const { unmount } = render(<HomeMyWork />);
    expect(state.embedded).toEqual(["me"]);

    unmount();
    expect(state.embedded).toEqual(["me", undefined]);
  });

  it("opens on the summary of the current user's work, with their profile beside it", () => {
    render(<HomeMyWork />);

    expect(screen.getByTestId("overview").getAttribute("data-user")).toBe("me");
    expect(screen.getByTestId("profile-sidebar")).toBeTruthy();
    expect(screen.queryByTestId("filter")).toBeNull();
  });

  it("has every tab of the Your work page", () => {
    render(<HomeMyWork />);

    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
      "profile.tabs.summary",
      "profile.tabs.assigned",
      "profile.tabs.created",
      "profile.tabs.subscribed",
      "profile.tabs.activity",
    ]);
  });

  it("shows the work items assigned to the user, with the filters, under the tab", () => {
    render(<HomeMyWork />);

    fireEvent.click(screen.getByRole("tab", { name: "profile.tabs.assigned" }));

    const issues = screen.getByTestId("issues");
    expect(issues.getAttribute("data-type")).toBe("assigned");
    expect(issues.getAttribute("data-user")).toBe("me");
    expect(screen.getByTestId("filter")).toBeTruthy();
    expect(screen.queryByTestId("overview")).toBeNull();
  });

  it.each(["created", "subscribed"])("shows the %s work items", (type) => {
    render(<HomeMyWork />);

    fireEvent.click(screen.getByRole("tab", { name: `profile.tabs.${type}` }));

    expect(screen.getByTestId("issues").getAttribute("data-type")).toBe(type);
  });

  it("shows the activity", () => {
    render(<HomeMyWork />);

    fireEvent.click(screen.getByRole("tab", { name: "profile.tabs.activity" }));

    expect(screen.getByTestId("activity")).toBeTruthy();
    expect(screen.queryByTestId("filter")).toBeNull();
  });

  it("switches in place when a card on the summary is clicked", () => {
    render(<HomeMyWork />);

    fireEvent.click(screen.getByText("go assigned"));

    expect(screen.getByTestId("issues").getAttribute("data-type")).toBe("assigned");
  });

  it("gives a guest only the summary", () => {
    state.isMember = false;
    render(<HomeMyWork />);

    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual(["profile.tabs.summary"]);
  });
});
