/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

type TPieProps = {
  className?: string;
  data: { key: string; value: number; name: string; color: string }[];
  cells: { key: string; fill: string }[];
  centerLabel?: { text?: string | number; className?: string };
  tooltipLabel?: string;
};
const pie = vi.hoisted(() => ({ props: undefined as unknown, bar: undefined as unknown, locale: "fa" }));

vi.mock("@plane/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key, currentLocale: pie.locale }),
  isRtlLanguage: (locale: string) => ["fa", "ar"].includes(locale),
}));
vi.mock("@plane/blocks/charts/bar-chart", () => ({
  BarChart: (props: unknown) => {
    pie.bar = props;
    return <div data-testid="bar-chart" />;
  },
}));
// the shared chart draws with recharts, which has no size in jsdom; what matters is what it is given
vi.mock("@plane/blocks/charts/pie-chart", () => ({
  PieChart: (props: unknown) => {
    pie.props = props;
    return <div data-testid="pie-chart" />;
  },
}));

import { LevelChart, PriorityChart, StatusDonut } from "./home-project-report-charts";

const drawn = () => pie.props as TPieProps;

describe("StatusDonut", () => {
  it("draws the module statuses with the shared pie chart, in the module status colours", () => {
    render(<StatusDonut counts={{ backlog: 1, "in-progress": 3, completed: 2 }} />);

    expect(screen.getByTestId("pie-chart")).toBeTruthy();
    expect(drawn().data.map((row) => [row.key, row.value])).toEqual([
      ["backlog", 1],
      ["in-progress", 3],
      ["completed", 2],
    ]);
    expect(drawn().cells.map((cell) => cell.fill)).toEqual(["#a3a3a2", "#f39e1f", "#16a34a"]);
    expect(drawn().data[1]?.name).toBe("project_modules.status.in_progress");
  });

  it("draws the pie large enough to read: 160px, with the total in a larger type", () => {
    render(<StatusDonut counts={{ backlog: 1, completed: 2 }} />);

    expect(drawn().className).toContain("size-40");
    expect(drawn().centerLabel?.className).toContain("text-h5-semibold");
  });

  it("puts the total in the middle and names the chart in its tooltip", () => {
    render(<StatusDonut counts={{ backlog: 1, completed: 2 }} />);

    expect(drawn().centerLabel?.text).toBe(3);
    expect(drawn().tooltipLabel).toBe("home.project_report.chart.status_title");
  });

  it("lists every key with its count, also the empty ones", () => {
    render(<StatusDonut counts={{ backlog: 0, completed: 2 }} />);

    expect(screen.getByText("project_modules.status.backlog")).toBeTruthy();
    expect(screen.getByText("project_modules.status.completed")).toBeTruthy();
    expect(screen.getByText("2")).toBeTruthy();
  });

  it("draws the work item state groups in the colours of the state groups", () => {
    render(
      <StatusDonut
        counts={{ unstarted: 4, started: 1 }}
        colors={{ unstarted: "#3f76ff", started: "#f59e0b" }}
        labelKey={(group) => `workspace_projects.state.${group}`}
        titleKey="home.project_report.chart.work_item_status_title"
      />
    );

    expect(drawn().cells.map((cell) => cell.fill)).toEqual(["#3f76ff", "#f59e0b"]);
    expect(drawn().tooltipLabel).toBe("home.project_report.chart.work_item_status_title");
    expect(screen.getByText("workspace_projects.state.started")).toBeTruthy();
  });

  it("leaves empty groups out of the pie but keeps them in the list", () => {
    render(<StatusDonut counts={{ backlog: 0, completed: 2 }} />);

    expect(drawn().data.map((row) => row.key)).toEqual(["completed"]);
  });
});

type TBarProps = {
  data: { key: string; name: string; progress: number }[];
  bars: { key: string; fill: (payload: { key: string }) => string }[];
  orientation?: string;
  reversed?: boolean;
  yAxis: { domain?: [number, number] };
};
const bars = () => pie.bar as TBarProps;

describe("PriorityChart", () => {
  const rows = [
    { priority: "urgent", work_items: 4, done_work_items: 1, progress: 25 },
    { priority: "none", work_items: 0, done_work_items: 0, progress: 0 },
  ];

  it("draws the progress of each priority with the shared bar chart, laid out horizontally", () => {
    pie.locale = "en";
    render(<PriorityChart rows={rows} />);

    expect(screen.getByTestId("bar-chart")).toBeTruthy();
    expect(bars().orientation).toBe("horizontal");
    expect(bars().yAxis.domain).toEqual([0, 100]);
    expect(bars().data.map((row) => [row.key, row.progress])).toEqual([
      ["urgent", 25],
      ["none", 0],
    ]);
  });

  it("names each bar with its priority and the number of work items", () => {
    render(<PriorityChart rows={rows} />);

    expect(bars().data[0]?.name).toBe("urgent (4)");
  });

  it("colours each bar by its priority", () => {
    render(<PriorityChart rows={rows} />);

    expect(bars().bars[0]?.fill({ key: "urgent" })).toBe("#ef4444");
    expect(bars().bars[0]?.fill({ key: "none" })).toBe("#9ca3af");
  });

  it("grows the bars from the right in a right-to-left language only", () => {
    pie.locale = "fa";
    render(<PriorityChart rows={rows} />);
    expect(bars().reversed).toBe(true);

    pie.locale = "en";
    render(<PriorityChart rows={rows} />);
    expect(bars().reversed).toBe(false);
  });
});

const row = (id: string, level: "epic" | "story" | "feature", progress: number) => ({
  id,
  name: id,
  level,
  status: "backlog",
  parent_id: null,
  work_items: 1,
  done_work_items: 0,
  value: null,
  done_value: null,
  progress,
});

describe("LevelChart", () => {
  it("draws the average progress of the modules of each level, in the level colour", () => {
    pie.locale = "en";
    render(
      <LevelChart
        groups={{ epic: [row("a", "epic", 20), row("b", "epic", 60)], story: [], feature: [row("c", "feature", 100)] }}
      />
    );

    expect(bars().orientation).toBe("horizontal");
    expect(bars().data.map((entry) => [entry.key, entry.progress])).toEqual([
      ["epic", 40],
      ["story", 0],
      ["feature", 100],
    ]);
    expect(bars().data[0]?.name).toBe("home.project_report.level.epic (2)");
    expect(bars().bars[0]?.fill({ key: "epic" })).toBe("#a855f7");
  });
});
