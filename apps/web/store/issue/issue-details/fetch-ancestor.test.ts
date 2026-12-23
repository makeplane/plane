/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it, vi } from "vitest";

vi.mock("@plane/blocks/toast", () => ({ setToast: vi.fn() }));
vi.mock("@plane/i18n", () => ({ i18nInstance: { t: (key: string) => key } }));

import { EIssueServiceType } from "@plane/types";
import { IssueStore } from "./issue.store";

const makeStore = (retrieve: ReturnType<typeof vi.fn>) => {
  const addIssue = vi.fn();
  const store = new IssueStore({ rootIssueStore: { issues: { addIssue } } } as never, EIssueServiceType.ISSUES);
  store.issueService = { retrieve } as never;
  return { store, addIssue };
};

describe("loading a parent higher up the path", () => {
  it("asks once when many cards need the same parent", async () => {
    const retrieve = vi.fn().mockResolvedValue({ id: "a" });
    const { store, addIssue } = makeStore(retrieve);

    await Promise.all([store.fetchAncestor("acme", "p1", "a"), store.fetchAncestor("acme", "p1", "a")]);

    expect(retrieve).toHaveBeenCalledTimes(1);
    expect(addIssue).toHaveBeenCalledTimes(1);
  });

  it("does not ask again for a parent that could not be opened", async () => {
    const retrieve = vi.fn().mockRejectedValue(new Error("403"));
    const { store } = makeStore(retrieve);

    await expect(store.fetchAncestor("acme", "p1", "a")).rejects.toThrow("403");
    await expect(store.fetchAncestor("acme", "p1", "a")).rejects.toThrow("403");

    expect(retrieve).toHaveBeenCalledTimes(1);
  });

  it("asks again after a successful load, so a parent that left the store comes back", async () => {
    const retrieve = vi.fn().mockResolvedValue({ id: "a" });
    const { store } = makeStore(retrieve);

    await store.fetchAncestor("acme", "p1", "a");
    await store.fetchAncestor("acme", "p1", "a");

    expect(retrieve).toHaveBeenCalledTimes(2);
  });
});
