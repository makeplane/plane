/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { beforeEach, describe, expect, it } from "vitest";
import type { TModuleDisplayFilters } from "@plane/types";
import { storage } from "@/lib/local-storage";
import { resetModuleLayoutsOnce } from "./module_filter.store";

const VERSION_KEY = "module_layout_version";

const saved = (layout: TModuleDisplayFilters["layout"]): Record<string, TModuleDisplayFilters> => ({
  "project-1": { favorites: false, layout, order_by: "name" },
});

describe("resetModuleLayoutsOnce", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("resets a layout saved before the tree default to tree on first load", () => {
    const result = resetModuleLayoutsOnce(saved("list"));
    expect(result["project-1"]?.layout).toBe("tree");
    expect(result["project-1"]?.order_by).toBe("name");
    expect(storage.get(VERSION_KEY)).toBe("tree");
  });

  it("keeps a layout the user picks after the reset", () => {
    resetModuleLayoutsOnce(saved("list"));
    const later = resetModuleLayoutsOnce(saved("list"));
    expect(later["project-1"]?.layout).toBe("list");
  });

  it("writes the marker even when nothing was saved, so a later pick is not reset", () => {
    resetModuleLayoutsOnce({});
    expect(storage.get(VERSION_KEY)).toBe("tree");
    const later = resetModuleLayoutsOnce(saved("board"));
    expect(later["project-1"]?.layout).toBe("board");
  });
});
