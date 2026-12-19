/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const access = vi.hoisted(() => ({ allowed: true as boolean | undefined }));

vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "acme" }) }));
vi.mock("./home-tabs-access", () => ({ useWorkspaceFeatureAccess: () => ({ allowed: access.allowed }) }));
vi.mock("./home-project-reports", () => ({
  PROJECT_REPORT_FLAG_CODE: "project_report",
  HomeProjectReports: () => <div data-testid="reports" />,
}));
vi.mock("./home-dashboard-widgets", () => ({ DashboardWidgets: () => <div data-testid="widgets" /> }));

import { HomeAtAGlance } from "./home-at-a-glance";

describe("the Home page At a glance tab", () => {
  beforeEach(() => {
    access.allowed = true;
  });

  it("gives the project reports the first two thirds and the widgets the last third", () => {
    render(<HomeAtAGlance />);

    const reports = screen.getByTestId("reports").parentElement!;
    const widgets = screen.getByTestId("widgets").parentElement!;
    expect(reports.parentElement).toBe(widgets.parentElement);
    expect(reports.parentElement?.className).toContain("lg:grid-cols-3");
    // always a grid: a `flex` here would fight a `lg:grid` for the same property, and whichever
    // stylesheet comes last wins, which leaves the columns stacked on some pages
    expect(reports.parentElement?.classList.contains("grid")).toBe(true);
    expect(reports.parentElement?.classList.contains("flex")).toBe(false);
    expect(reports.className).toContain("lg:col-span-2");
    expect(widgets.className).toContain("lg:col-span-1");
    // the reports come first, so they take the start edge in left-to-right and right-to-left alike
    expect(reports.compareDocumentPosition(widgets) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("leaves the greeting to the tab row of the page", () => {
    render(<HomeAtAGlance />);

    expect(screen.queryByTestId("greeting")).toBeNull();
  });

  it("keeps one centred column of widgets when the plan has no project reports", () => {
    access.allowed = false;
    render(<HomeAtAGlance />);

    expect(screen.queryByTestId("reports")).toBeNull();
    const widgets = screen.getByTestId("widgets").parentElement!;
    expect(widgets.className).toContain("max-w-[750px]");
    expect(widgets.parentElement?.className).not.toContain("grid-cols-3");
  });
});
