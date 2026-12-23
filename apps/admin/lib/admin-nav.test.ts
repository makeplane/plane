/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { RouteConfigEntry } from "@react-router/dev/routes";
import { describe, expect, it } from "vitest";
import routes from "../app/routes";
import { useSidebarMenu } from "../hooks/use-sidebar-menu";
import { isSectionActive, movedPath, tabsFor } from "./admin-nav";

const registered = (entries: RouteConfigEntry[]): string[] =>
  entries.flatMap((entry) => [...(entry.path ? [`/${entry.path}/`] : []), ...registered(entry.children ?? [])]);

const tabs = (pathname: string) => tabsFor(pathname).map((tab) => tab.href);

const ACCESS_TABS = [
  "/plans-access/plans/",
  "/plans-access/workspaces/",
  "/plans-access/feature-flags/",
  "/plans-access/access-log/",
];

describe("plans and access section", () => {
  it("holds plans, workspaces, feature flags and refused access, on a workspace's own page too", () => {
    expect(tabs("/plans-access/plans/")).toEqual(ACCESS_TABS);
    expect(tabs("/plans-access/workspaces/acme/")).toEqual(ACCESS_TABS);
  });

  it("leaves billing with money and gateway pages only", () => {
    expect(tabs("/billing/analytics/")).toEqual([
      "/billing/analytics/",
      "/billing/transactions/",
      "/billing/payment-queue/",
      "/billing/sms-report/",
      "/billing/gateways/",
      "/billing/routing/",
    ]);
  });

  it("has its own main menu item right after billing", () => {
    const hrefs = useSidebarMenu().map((item) => item.href);
    expect(hrefs[hrefs.indexOf("/billing/analytics/") + 1]).toBe("/plans-access/plans/");
  });

  it("registers a route for every menu item and tab", () => {
    const paths = registered(routes);
    const linked = [
      ...useSidebarMenu().map((item) => item.href),
      ...tabs("/billing/analytics/"),
      ...tabs("/plans-access/plans/"),
    ];
    expect(linked.filter((href) => !paths.includes(href))).toEqual([]);
  });

  it("marks the menu item of the section on screen", () => {
    expect(isSectionActive("/plans-access/plans/", "/plans-access/workspaces/acme/")).toBe(true);
    expect(isSectionActive("/billing/analytics/", "/billing/transactions/")).toBe(true);
    expect(isSectionActive("/billing/analytics/", "/plans-access/plans/")).toBe(false);
    expect(isSectionActive("/workspace/", "/plans-access/workspaces/")).toBe(false);
  });

  it("sends the bare billing address to the first billing tab", () => {
    expect(registered(routes)).toContain("/billing/");
    expect(movedPath("/billing/")).toBe("/billing/analytics/");
  });

  it("forwards the old addresses", () => {
    expect(movedPath("/billing/plans/")).toBe("/plans-access/plans/");
    expect(movedPath("/billing/workspaces/acme/")).toBe("/plans-access/workspaces/acme/");
    expect(movedPath("/billing/feature-flags")).toBe("/plans-access/feature-flags/");
    expect(movedPath("/billing/access-log/")).toBe("/plans-access/access-log/");
    expect(movedPath("/plans-access/")).toBe("/plans-access/plans/");
  });
});
