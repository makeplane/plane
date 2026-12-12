/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

const setToast = vi.hoisted(() => vi.fn());
vi.mock("@plane/blocks/toast", () => ({ setToast }));
vi.mock("@plane/i18n", () => ({ i18nInstance: { t: (key: string) => key } }));

import { IssueRelationStore } from "./relation.store";

const makeStore = () =>
  new IssueRelationStore({
    rootIssueStore: { workspaceSlug: "acme" },
    activity: { fetchActivities: vi.fn() },
  } as never);

describe("work item relations", () => {
  beforeEach(() => setToast.mockClear());

  it("removing a relation takes only that item off the other side", async () => {
    const store = makeStore();
    store.relationMap = { a: { blocked_by: ["b"] }, b: { blocking: ["a", "x"] } } as never;
    store.issueRelationService = { deleteIssueRelation: vi.fn().mockResolvedValue({}) } as never;

    await store.removeRelation("acme", "p1", "a", "blocked_by", "b");

    expect(store.relationMap.b.blocking).toEqual(["x"]);
    expect(store.relationMap.a.blocked_by).toEqual([]);
  });

  it("says why a blocking relation was refused and keeps the list unchanged", async () => {
    const store = makeStore();
    store.issueRelationService = {
      createIssueRelations: vi.fn().mockRejectedValue({ error: "loop", error_code: 4106 }),
    } as never;

    await store.createRelation("acme", "p1", "a", "blocked_by", ["b"]);

    expect(setToast).toHaveBeenCalledWith({
      type: "error",
      title: "issue.blocked.errors.title",
      message: "issue.blocked.errors.loop",
    });
    expect(store.relationMap.a).toBeUndefined();
  });
});
