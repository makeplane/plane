/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { RouteConfigEntry } from "@react-router/dev/routes";
import { describe, expect, it } from "vitest";
import { WORKSPACE_SETTINGS } from "@plane/constants";
import { coreRoutes } from "../app/routes/core";

const registered = (routes: RouteConfigEntry[]): string[] =>
  routes.flatMap((entry) => [...(entry.path ? [entry.path] : []), ...registered(entry.children ?? [])]);

describe("workspace settings routes", () => {
  it("registers a route for every page the settings sidebar links to", () => {
    const paths = registered(coreRoutes);
    const missing = Object.values(WORKSPACE_SETTINGS)
      .map(({ href }) => `:workspaceSlug${href.replace(/\/$/, "")}`)
      .filter((path) => !paths.includes(path));

    expect(missing).toEqual([]);
  });
});
