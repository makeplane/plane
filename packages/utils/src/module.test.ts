/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
// plane imports
import type { IModule } from "@plane/types";
// local imports
import { orderModules } from "./module";

const buildModule = (
  id: string,
  total_issues: number,
  target_date: string | null,
  created_at: string
): IModule =>
  ({
    id,
    name: id,
    total_issues,
    completed_issues: 0,
    cancelled_issues: 0,
    target_date,
    created_at,
    status: "backlog",
    sort_order: 0,
  }) as unknown as IModule;

// deliberately not in count or date order
const modules = (): IModule[] => [
  buildModule("two", 2, null, "2026-01-05T00:00:00Z"),
  buildModule("nine", 9, "2026-03-01T00:00:00Z", "2026-01-10T00:00:00Z"),
  buildModule("none", 0, "2026-02-15T00:00:00Z", "2026-01-01T00:00:00Z"),
  buildModule("five", 5, "2026-01-10T00:00:00Z", "2026-01-08T00:00:00Z"),
];

const ids = (ordered: IModule[]) => ordered.map((module) => module.id);

describe("orderModules", () => {
  it("sorts ascending by work items", () => {
    expect(ids(orderModules(modules(), "issues_length"))).toEqual(["none", "two", "five", "nine"]);
  });

  it("sorts descending by work items instead of keeping the incoming order", () => {
    expect(ids(orderModules(modules(), "-issues_length"))).toEqual(["nine", "five", "two", "none"]);
  });

  it("sorts ascending by due date, modules without a due date last", () => {
    expect(ids(orderModules(modules(), "target_date"))).toEqual(["five", "none", "nine", "two"]);
  });

  it("sorts descending by due date instead of keeping the incoming order", () => {
    expect(ids(orderModules(modules(), "-target_date"))).toEqual(["nine", "none", "five", "two"]);
  });

  it("sorts descending by created at, newest first", () => {
    expect(ids(orderModules(modules(), "-created_at"))).toEqual(["nine", "five", "two", "none"]);
  });
});
