/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ECalendarSystem } from "@plane/types";

// values follow the key, so a test can read what a sentence was filled with
const translate = vi.hoisted(
  () => (key: string, values?: Record<string, unknown>) => (values ? `${key}:${Object.values(values).join("/")}` : key)
);

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: translate }) }));

import { TeamDashboardCharts } from "./charts";
import type { TTeamDashboard, TTeamFigures } from "./service";

const team = (name: string, delivered: number, estimated = 0, spent = 0): TTeamDashboard["teams"][number] => ({
  id: name,
  name,
  member_ids: [],
  figures: {
    delivered,
    with_due_date: 0,
    on_time: 0,
    overdue: 0,
    logged_seconds: 0,
    points: { estimated: 0, spent: 0, measured: 0 },
    time: { estimated, spent, measured: estimated || spent ? 1 : 0 },
    cost: [],
    categories: {},
  } satisfies TTeamFigures,
});

const data: TTeamDashboard = {
  from: "2026-03-01",
  to: "2026-03-10",
  overall: {
    delivered: 8,
    weeks: [
      { start: "2026-03-01", end: "2026-03-03", delivered: 3 },
      { start: "2026-03-04", end: "2026-03-10", delivered: 5 },
    ],
    categories: { Feature: 2, Bug: 4 },
  },
  teams: [team("Quality", 2), team("Backend", 7, 10.5, 8)],
  members: [],
  views: { points: "ok", time: "ok", cost: "ok", categories: "ok" },
  logged_time: true,
  category_values: ["Bug", "Feature"],
};

const show = (over: Partial<TTeamDashboard> = {}) => render(<TeamDashboardCharts data={{ ...data, ...over }} />);

const card = (name: string) => screen.getByRole("region", { name: `team_dashboard.${name}` });
const items = (name: string) =>
  within(card(name))
    .queryAllByRole("listitem")
    .map((item) => item.textContent);

describe("TeamDashboardCharts", () => {
  it("shows what was delivered in each week and altogether", () => {
    show();

    expect(within(card("chart_weekly")).getByText("team_dashboard.chart_total:8")).toBeTruthy();
    expect(items("chart_weekly")).toEqual([
      expect.stringContaining("Mar 01 – Mar 03: 3"),
      expect.stringContaining("Mar 04 – Mar 10: 5"),
    ]);
  });

  it("writes the dates in the calendar of the reader", () => {
    render(<TeamDashboardCharts data={data} calendarSystem={ECalendarSystem.PERSIAN} />);

    expect(items("chart_weekly")[0]).toContain("اسفند");
    expect(items("chart_weekly")[0]).not.toContain("Mar");
  });

  it("fades a short oldest week and says so, so that it does not read as a rise", () => {
    show();

    const bars = within(card("chart_weekly")).getAllByRole("listitem");
    expect(bars.map((bar) => bar.hasAttribute("data-short"))).toEqual([true, false]);
    expect(within(card("chart_weekly")).getByText("team_dashboard.chart_short_week:3")).toBeTruthy();
  });

  it("does not mark the only week of a short range, which has nothing to be compared with", () => {
    show({
      overall: { delivered: 1, weeks: [{ start: "2026-03-10", end: "2026-03-10", delivered: 1 }], categories: {} },
    });

    expect(within(card("chart_weekly")).queryByText(/chart_short_week/)).toBeNull();
  });

  it("says nothing about short weeks when all are whole", () => {
    show({
      overall: { delivered: 1, weeks: [{ start: "2026-03-04", end: "2026-03-10", delivered: 1 }], categories: {} },
    });

    expect(within(card("chart_weekly")).queryByText(/chart_short_week/)).toBeNull();
  });

  it("adds the year to the ends of a long range, whose day and month can be the same", () => {
    show({
      overall: {
        delivered: 2,
        weeks: [
          { start: "2025-03-10", end: "2025-03-16", delivered: 1 },
          { start: "2026-03-04", end: "2026-03-10", delivered: 1 },
        ],
        categories: {},
      },
    });

    const chart = within(card("chart_weekly"));
    expect(chart.getByText("Mar 10, 2025")).toBeTruthy();
    expect(chart.getByText("Mar 10, 2026")).toBeTruthy();
  });

  it("lists the teams, the one that delivered most first", () => {
    show();

    expect(items("chart_teams")).toEqual(["Backend7", "Quality2"]);
  });

  it("shares the delivered work among the categories and says how much has none", () => {
    show();

    expect(items("chart_categories")).toEqual([
      "Bugteam_dashboard.chart_share:4/50",
      "Featureteam_dashboard.chart_share:2/25",
    ]);
    expect(within(card("chart_categories")).getByText("team_dashboard.chart_uncategorized:2")).toBeTruthy();
  });

  it("sets estimated against spent time for the teams that have both", () => {
    show();

    expect(items("chart_time")).toEqual(["Backend10.5h8h"]);
  });

  it("says why a chart cannot be filled", () => {
    show({ views: { points: "ok", time: "not_available", cost: "ok", categories: "no_attribute" } });

    expect(within(card("chart_categories")).getByText("team_dashboard.no_attribute")).toBeTruthy();
    expect(within(card("chart_time")).getByText("team_dashboard.not_available")).toBeTruthy();
    expect(items("chart_time")).toEqual([]);
  });

  it("says that nothing was delivered instead of drawing empty charts", () => {
    show({
      overall: { delivered: 0, weeks: [{ start: "2026-03-01", end: "2026-03-07", delivered: 0 }], categories: {} },
      teams: [team("Backend", 0)],
    });

    for (const name of ["chart_weekly", "chart_teams", "chart_categories"]) {
      expect(within(card(name)).getByText("team_dashboard.chart_nothing")).toBeTruthy();
      expect(items(name)).toEqual([]);
    }
    expect(within(card("chart_time")).getByText("team_dashboard.chart_nothing_measured")).toBeTruthy();
  });
});
