/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { buildPageTree, getPageDescendantIds } from "./page";

const page = (id: string, parent: string | null = null) => ({ id, parent });

describe("buildPageTree", () => {
  it("nests pages under their parent and keeps the input order at every level", () => {
    const tree = buildPageTree([page("b"), page("a"), page("a2", "a"), page("a1", "a"), page("a1x", "a1")]);

    expect(tree.rootIds).toEqual(["b", "a"]);
    expect(tree.childIdsByParentId).toEqual({ a: ["a2", "a1"], a1: ["a1x"] });
  });

  it("shows a page whose parent is not visible at the top level", () => {
    // "hidden" is someone else's private page, so it is not in the list
    const tree = buildPageTree([page("a"), page("orphan", "hidden"), page("orphanChild", "orphan")]);

    expect(tree.rootIds).toEqual(["a", "orphan"]);
    expect(tree.childIdsByParentId).toEqual({ orphan: ["orphanChild"] });
  });

  it("never drops pages that form a cycle", () => {
    const tree = buildPageTree([page("x", "y"), page("y", "x"), page("z", "z")]);

    expect(tree.rootIds.toSorted()).toEqual(["x", "y", "z"]);
    expect(tree.childIdsByParentId).toEqual({});
  });

  it("treats a missing parent as a top level page", () => {
    expect(buildPageTree([{ id: "a", parent: undefined }]).rootIds).toEqual(["a"]);
  });
});

describe("getPageDescendantIds", () => {
  const pages = [page("root"), page("child", "root"), page("grandchild", "child"), page("other")];

  it("returns every page below the given page", () => {
    expect([...getPageDescendantIds("root", pages)].toSorted()).toEqual(["child", "grandchild"]);
  });

  it("returns nothing for a leaf page", () => {
    expect(getPageDescendantIds("grandchild", pages).size).toBe(0);
  });

  it("stops on cycles", () => {
    expect([...getPageDescendantIds("x", [page("x", "y"), page("y", "x")])]).toEqual(["y"]);
  });
});
