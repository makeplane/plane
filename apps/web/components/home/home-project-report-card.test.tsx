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

    expect(await screen.findByText("Checkout")).toBeTruthy();
    expect(screen.getByText("Apollo")).toBeTruthy();
    expect(screen.getByText("home.project_report.widgets.progress")).toBeTruthy();
  });

  it("leaves the project name and summary widgets to the page when embedded", async () => {
    renderCard("embedded");

    expect(await screen.findByText("Checkout")).toBeTruthy();
    expect(screen.queryByText("Apollo")).toBeNull();
    expect(screen.queryByText("home.project_report.widgets.progress")).toBeNull();
    expect(screen.getByText("home.project_report.attribute")).toBeTruthy();
    expect(screen.getByText("home.project_report.chart.status_title")).toBeTruthy();
  });

  it("names the currency of a cost attribute beside its value", async () => {
    report.attributes = [{ id: "a1", name: "Cost", type: "cost", is_primary: true, currency: "IRR" }] as never;
    report.project = { ...report.project, value: 1200, done_value: 800 } as never;
    report.value_available = true;

    renderCard();

    expect(await screen.findByText("800/1,200 \u2068ریال\u2069")).toBeTruthy();
  });
});
