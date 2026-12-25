/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { coreSidebarMenuLinks } from "@/hooks/use-sidebar-menu/core";
import { HELP_TOPICS } from "./topics";

describe("admin guides", () => {
  it("has both languages for every text", () => {
    const texts = HELP_TOPICS.flatMap((topic) => [
      topic.title,
      ...topic.sections.flatMap((section) => [section.title, ...section.body]),
    ]);
    expect(texts.filter(([fa, en]) => !fa.trim() || !en.trim())).toEqual([]);
  });

  it("is about a screen the menu has", () => {
    const screens = new Set(Object.values(coreSidebarMenuLinks).map((link) => link.href));
    expect(HELP_TOPICS.filter((topic) => !screens.has(topic.href))).toEqual([]);
  });
});
