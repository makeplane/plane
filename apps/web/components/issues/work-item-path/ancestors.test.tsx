/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { TIssue } from "@plane/types";
import { WorkItemHigherAncestors } from "./higher-ancestors";
import { getWorkItemAncestors } from "./ancestors";

const issue = (id: string, sequence: number, parent: string | null) =>
  ({ id, sequence_id: sequence, parent_id: parent, project_id: "p1", name: `item ${sequence}` }) as TIssue;

const store = vi.hoisted(() => ({ issues: {} as Record<string, TIssue>, fetchAncestor: vi.fn() }));

vi.mock("@/hooks/store/use-issue-detail", () => ({
  useIssueDetail: () => ({
    issue: { getIssueById: (id: string) => store.issues[id], fetchAncestor: store.fetchAncestor },
  }),
}));
vi.mock("@/hooks/store/use-project", () => ({ useProject: () => ({ getProjectIdentifierById: () => "WEB" }) }));

beforeEach(() => {
  store.issues = {
    a: issue("a", 2, null),
    b: issue("b", 17, "a"),
    c: issue("c", 18, "b"),
    d: issue("d", 19, "c"),
  };
  store.fetchAncestor.mockReset().mockResolvedValue(undefined);
});
afterEach(cleanup);

const get = (id: string) => store.issues[id];
const show = (issueId: string) =>
  render(<WorkItemHigherAncestors workspaceSlug="acme" issueId={issueId} />, { wrapper: MemoryRouter });

describe("getWorkItemAncestors", () => {
  it("lists every parent above a work item, from the top down", () => {
    const { ancestors, missingId } = getWorkItemAncestors("d", get);

    expect(ancestors.map((item) => item.id)).toEqual(["a", "b", "c"]);
    expect(missingId).toBeUndefined();
  });

  it("names the first parent that is not loaded yet", () => {
    delete store.issues.a;

    const { ancestors, missingId } = getWorkItemAncestors("d", get);

    expect(ancestors.map((item) => item.id)).toEqual(["b", "c"]);
    expect(missingId).toBe("a");
  });

  it("stops instead of looping when parents point at each other", () => {
    store.issues.a = issue("a", 2, "d");

    expect(getWorkItemAncestors("d", get).ancestors.map((item) => item.id)).toEqual(["a", "b", "c"]);
  });
});

describe("WorkItemHigherAncestors", () => {
  it("links each parent above the direct one", () => {
    show("d");

    const links = screen.getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual(["WEB-2", "WEB-17"]);
    expect(links.map((link) => link.getAttribute("href"))).toEqual(["/acme/browse/WEB-2/", "/acme/browse/WEB-17/"]);
  });

  it("loads a parent the page does not have yet", () => {
    delete store.issues.a;

    show("d");

    expect(store.fetchAncestor).toHaveBeenCalledWith("acme", "p1", "a");
  });

  it("shows nothing for a work item with no grandparent", () => {
    const { container } = show("b");

    expect(container.textContent).toBe("");
  });
});
