/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { TIssue } from "@plane/types";

const state = vi.hoisted(() => ({
  allowed: true as boolean | undefined,
  issues: {} as Record<string, TIssue>,
  fetchAncestor: vi.fn(),
}));

vi.mock("@plane/i18n", () => ({
  useTranslation: () => ({
    t: (key: string, params?: Record<string, number>) => (params ? `${key} ${Object.values(params)[0]}` : key),
  }),
}));
vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "acme" }) }));
vi.mock("@/components/home/home-tabs-access", () => ({
  useWorkspaceFeatureAccess: () => ({ allowed: state.allowed }),
}));
vi.mock("@/hooks/store/use-issue-detail", () => ({
  useIssueDetail: () => ({
    issue: { getIssueById: (id: string) => state.issues[id], fetchAncestor: state.fetchAncestor },
  }),
}));
vi.mock("@/hooks/store/use-project", () => ({ useProject: () => ({ getProjectIdentifierById: () => "WEB" }) }));

import { WorkItemCardChildrenBadge, WorkItemCardHierarchy } from "./card-hierarchy";

const issue = (id: string, sequence: number, parent: string | null, children = 0) =>
  ({
    id,
    sequence_id: sequence,
    parent_id: parent,
    project_id: "p1",
    name: `item ${sequence}`,
    sub_issues_count: children,
  }) as TIssue;

const show = (id: string) => render(<WorkItemCardHierarchy issue={state.issues[id]} />);

beforeEach(() => {
  state.allowed = true;
  state.issues = { a: issue("a", 10, null, 1), b: issue("b", 14, "a", 1), c: issue("c", 21, "b") };
  state.fetchAncestor.mockReset().mockResolvedValue(undefined);
});
afterEach(cleanup);

describe("where a sub-item card sits", () => {
  it("names the direct parent and says the level", () => {
    show("b");

    expect(screen.getByText("WEB-10 · item 10")).toBeTruthy();
    expect(screen.getByText("issue.card_hierarchy.level 2")).toBeTruthy();
    expect(screen.queryByText("…")).toBeNull();
  });

  it("says that there are parents above the direct one", () => {
    show("c");

    expect(screen.getByText("WEB-14 · item 14")).toBeTruthy();
    expect(screen.getByText("…")).toBeTruthy();
    expect(screen.getByText("issue.card_hierarchy.level 3")).toBeTruthy();
  });

  it("marks a top item with nothing", () => {
    const { container } = show("a");

    expect(container.innerHTML).toBe("");
  });

  it("asks for a missing parent and marks the card without a level meanwhile", () => {
    delete state.issues.a;

    show("b");

    expect(state.fetchAncestor).toHaveBeenCalledWith("acme", "p1", "a");
    expect(screen.getByText("issue.card_hierarchy.sub_item")).toBeTruthy();
    expect(screen.queryByText(/card_hierarchy\.level/)).toBeNull();
  });

  it.each([false, undefined])("shows nothing and loads nothing while the feature is %s", (allowed) => {
    state.allowed = allowed;
    delete state.issues.a;

    const { container } = show("b");

    expect(container.innerHTML).toBe("");
    expect(state.fetchAncestor).not.toHaveBeenCalled();
  });
});

describe("the sub-items of a card", () => {
  it("counts them", () => {
    render(<WorkItemCardChildrenBadge issue={state.issues.a} />);

    expect(screen.getByText("issue.card_hierarchy.children 1")).toBeTruthy();
  });

  it("is absent without sub-items or without the feature", () => {
    const { container, unmount } = render(<WorkItemCardChildrenBadge issue={state.issues.c} />);
    expect(container.innerHTML).toBe("");
    unmount();

    state.allowed = false;
    expect(render(<WorkItemCardChildrenBadge issue={state.issues.a} />).container.innerHTML).toBe("");
  });
});
