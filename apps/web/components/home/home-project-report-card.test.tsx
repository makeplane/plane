/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { SWRConfig } from "swr";
import { describe, expect, it, vi } from "vitest";

const report = vi.hoisted(() => {
  const figures = { work_items: 2, done_work_items: 1, value: null, done_value: null, progress: 50 };
  return {
    selected_attribute_id: "a1",
    attributes: [{ id: "a1", name: "Points", type: "points", is_primary: true }],
    value_available: false,
    project: figures,
    module_status: { backlog: 1 },
    modules: [{ ...figures, id: "m1", name: "Checkout", level: "epic", status: "backlog", parent_id: null }],
    work_item_status: { backlog: 0, unstarted: 1, started: 0, completed: 1, cancelled: 0 } as Record<string, number>,
    work_item_priority: [
      { priority: "urgent", work_items: 2, done_work_items: 1, progress: 50 },
      { priority: "high", work_items: 0, done_work_items: 0, progress: 0 },
    ] as { priority: string; work_items: number; done_work_items: number; progress: number }[],
  };
});

// the shared pie chart draws with recharts, which has no size in jsdom
vi.mock("@plane/blocks/charts/pie-chart", () => ({ PieChart: () => <div data-testid="pie-chart" /> }));
vi.mock("@plane/blocks/charts/bar-chart", () => ({ BarChart: () => <div data-testid="bar-chart" /> }));
vi.mock("@plane/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key, currentLocale: "en" }),
  isRtlLanguage: () => false,
}));
vi.mock("@/hooks/store/use-project", () => ({
  useProject: () => ({ getProjectById: () => ({ name: "Apollo", logo_props: {} }) }),
}));
vi.mock("./home-project-report.service", () => ({
  HomeProjectReportService: class {
    moduleReport = () => Promise.resolve(report);
  },
  WORK_ITEMS_ATTRIBUTE_TYPE: "work_items",
}));

import { HomeProjectReportCard } from "./home-project-report-card";

const renderCard = (variant?: "card" | "embedded", extra: Record<string, unknown> = {}) =>
  render(
    <SWRConfig value={{ provider: () => new Map() }}>
      <HomeProjectReportCard workspaceSlug="acme" projectId="p1" variant={variant} {...extra} />
    </SWRConfig>
  );

describe("HomeProjectReportCard", () => {
  it("names the project and shows its summary widgets by default", async () => {
    renderCard();

    expect(await screen.findByText("home.project_report.widgets.progress")).toBeTruthy();
    expect(screen.getByText("Apollo")).toBeTruthy();
  });

  it("lets the project be chosen from a select in the header when there are projects to choose from", async () => {
    renderCard("card", {
      projects: [
        { id: "p1", name: "Apollo" },
        { id: "p2", name: "Borealis" },
      ],
      onProjectChange: () => {},
    });

    // the select shows the chosen project, as a button until it is opened
    expect(await screen.findByRole("button", { name: "Apollo" })).toBeTruthy();
  });

  it("titles the frame, ahead of the project, and leaves the embedded variant untitled", async () => {
    const { container, unmount } = renderCard("card", {
      projects: [
        { id: "p1", name: "Apollo" },
        { id: "p2", name: "Borealis" },
      ],
      onProjectChange: () => {},
    });

    const title = await screen.findByText("home.project_report.title");
    const select = await screen.findByRole("button", { name: "Apollo" });
    // the title comes first in the header, then the project select
    expect(title.compareDocumentPosition(select) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(container.contains(title)).toBe(true);
    unmount();

    renderCard("embedded");
    await screen.findByText("home.project_report.widgets.modules");
    expect(screen.queryByText("home.project_report.title")).toBeNull();
  });

  it("keeps the plain project name when there is nothing to choose between", async () => {
    renderCard("card", { projects: [{ id: "p1", name: "Apollo" }], onProjectChange: () => {} });

    expect(await screen.findByText("Apollo")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Apollo" })).toBeNull();
  });

  it("leaves the list of modules by level out of the Home page, where the charts are enough", async () => {
    renderCard();

    expect(await screen.findByText("home.project_report.chart.level_title")).toBeTruthy();
    expect(screen.queryByText("home.project_report.modules_by_level")).toBeNull();
    expect(screen.queryByText("Checkout")).toBeNull();
  });

  it("leaves the project name and summary widgets to the page when embedded", async () => {
    renderCard("embedded");

    expect(await screen.findByText("Checkout")).toBeTruthy();
    expect(screen.getByText("home.project_report.modules_by_level")).toBeTruthy();
    expect(screen.queryByText("Apollo")).toBeNull();
    expect(screen.queryByText("home.project_report.widgets.progress")).toBeNull();
    expect(screen.getByText("home.project_report.attribute")).toBeTruthy();
    expect(screen.getByText("home.project_report.chart.status_title")).toBeTruthy();
  });

  it("charts the work items by state group and by priority, like the modules", async () => {
    renderCard();

    expect(await screen.findByText("home.project_report.chart.work_item_status_title")).toBeTruthy();
    expect(screen.getByText("workspace_projects.state.completed")).toBeTruthy();
    expect(screen.getByText("home.project_report.chart.work_item_priority_title")).toBeTruthy();
    // module levels and work item priorities are both bar charts
    expect(screen.getAllByTestId("bar-chart")).toHaveLength(2);
    expect(screen.getAllByTestId("pie-chart")).toHaveLength(2);
  });

  it("charts the work items on the project page too", async () => {
    renderCard("embedded");

    expect(await screen.findByText("home.project_report.chart.work_item_status_title")).toBeTruthy();
    expect(screen.getByText("home.project_report.chart.work_item_priority_title")).toBeTruthy();
  });

  it("still shows the module charts when the server sends no work item figures", async () => {
    const figures = report as Record<string, unknown>;
    const { work_item_status, work_item_priority } = report;
    figures.work_item_status = undefined;
    figures.work_item_priority = undefined;
    try {
      renderCard();

      expect(await screen.findByText("home.project_report.chart.status_title")).toBeTruthy();
      expect(screen.queryByText("home.project_report.chart.work_item_status_title")).toBeNull();
    } finally {
      figures.work_item_status = work_item_status;
      figures.work_item_priority = work_item_priority;
    }
  });

  it("names the currency of a cost attribute beside its value", async () => {
    report.attributes = [{ id: "a1", name: "Cost", type: "cost", is_primary: true, currency: "IRR" }] as never;
    report.project = { ...report.project, value: 1200, done_value: 800 } as never;
    report.value_available = true;

    renderCard();

    expect(await screen.findByText("800/1,200 \u2068ریال\u2069")).toBeTruthy();
  });

  it("names the work items count in the user's language, beside the estimates", async () => {
    report.attributes = [
      { id: "a1", name: "Points", type: "points", is_primary: true },
      { id: "work_items", name: "Work items", type: "work_items", is_primary: false },
    ] as never;
    report.selected_attribute_id = "work_items";
    report.value_available = true;

    renderCard();

    expect((await screen.findAllByText("common.work_items")).length).toBeGreaterThan(0);
    expect(screen.queryByText("Work items")).toBeNull();
  });
});
