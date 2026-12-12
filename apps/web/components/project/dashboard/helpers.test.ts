/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { projectDashboardUrl, projectNameClick } from "./helpers";

const urls = { dashboardUrl: "/acme/projects/p1/dashboard", defaultTabUrl: "/acme/projects/p1/issues" };

describe("projectDashboardUrl", () => {
  it("points at the project's dashboard route", () => {
    expect(projectDashboardUrl("acme", "p1")).toBe("/acme/projects/p1/dashboard");
  });
});

describe("projectNameClick", () => {
  it.each([true, false])("opens the dashboard and the submenu in accordion mode (open before: %s)", (isListOpen) => {
    expect(projectNameClick({ ...urls, dashboardAllowed: true, isAccordionMode: true, isListOpen })).toEqual({
      href: urls.dashboardUrl,
      navigateTo: urls.dashboardUrl,
      listOpen: true,
    });
  });

  it("opens the dashboard in tabbed mode, whatever the default tab", () => {
    expect(projectNameClick({ ...urls, dashboardAllowed: true, isAccordionMode: false, isListOpen: false })).toEqual({
      href: urls.dashboardUrl,
      navigateTo: urls.dashboardUrl,
      listOpen: false,
    });
  });

  it.each([false, undefined])("only toggles the submenu in accordion mode when access is %s", (dashboardAllowed) => {
    expect(projectNameClick({ ...urls, dashboardAllowed, isAccordionMode: true, isListOpen: true })).toEqual({
      href: urls.defaultTabUrl,
      navigateTo: null,
      listOpen: false,
    });
  });

  it.each([false, undefined])("opens the default tab in tabbed mode when access is %s", (dashboardAllowed) => {
    expect(projectNameClick({ ...urls, dashboardAllowed, isAccordionMode: false, isListOpen: false })).toEqual({
      href: urls.defaultTabUrl,
      navigateTo: urls.defaultTabUrl,
      listOpen: false,
    });
  });
});
