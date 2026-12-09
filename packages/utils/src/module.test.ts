import { describe, expect, it } from "vitest";
import type { IModule } from "@plane/types";
import { orderModules } from "./module";

const makeModule = (overrides: Partial<IModule> & { id: string }): IModule =>
  ({
    name: overrides.id,
    total_issues: 0,
    completed_issues: 0,
    cancelled_issues: 0,
    target_date: null,
    created_at: "2026-01-01T00:00:00Z",
    sort_order: 0,
    ...overrides,
  }) as IModule;

describe("orderModules", () => {
  const modules = [
    makeModule({ id: "m1", total_issues: 2, target_date: "2026-03-10", created_at: "2026-01-02T00:00:00Z" }),
    makeModule({ id: "m2", total_issues: 10, target_date: "2026-03-20", created_at: "2026-01-03T00:00:00Z" }),
    makeModule({ id: "m3", total_issues: 5, target_date: null, created_at: "2026-01-01T00:00:00Z" }),
  ];

  it("orders by issues_length ascending and descending", () => {
    expect(orderModules(modules, "issues_length").map((m) => m.id)).toEqual(["m1", "m3", "m2"]);
    expect(orderModules(modules, "-issues_length").map((m) => m.id)).toEqual(["m2", "m3", "m1"]);
  });

  it("orders by target_date ascending and descending", () => {
    expect(orderModules(modules, "target_date").map((m) => m.id)).toEqual(["m1", "m2", "m3"]);
    expect(orderModules(modules, "-target_date").map((m) => m.id)).toEqual(["m2", "m1", "m3"]);
  });

  it("orders by created_at ascending and descending", () => {
    expect(orderModules(modules, "created_at").map((m) => m.id)).toEqual(["m3", "m1", "m2"]);
    expect(orderModules(modules, "-created_at").map((m) => m.id)).toEqual(["m2", "m1", "m3"]);
  });
});
