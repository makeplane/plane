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

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/store/use-project", () => ({
  useProject: () => ({ getProjectById: () => ({ name: "Apollo", logo_props: {} }) }),
}));
vi.mock("./home-project-report.service", () => ({
  HomeProjectReportService: class {
    moduleReport = () => Promise.resolve(report);
  },
}));

import { HomeProjectReportCard } from "./home-project-report-card";

const renderCard = (variant?: "card" | "embedded") =>
  render(
    <SWRConfig value={{ provider: () => new Map() }}>
      <HomeProjectReportCard workspaceSlug="acme" projectId="p1" variant={variant} />
    </SWRConfig>
  );

describe("HomeProjectReportCard", () => {
  it("names the project and shows its summary widgets by default", async () => {
    renderCard();

    expect(await screen.findByText("home.project_report.widgets.progress")).toBeTruthy();
    expect(screen.getByText("Apollo")).toBeTruthy();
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
    expect(screen.getByText("urgent")).toBeTruthy();
    expect(screen.getByText("high")).toBeTruthy();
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
});
