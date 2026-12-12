/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

// values follow the key, so a test can read what a sentence was filled with
const translate = vi.hoisted(
  () => (key: string, params?: Record<string, unknown>) => (params ? `${key}:${Object.values(params).join("/")}` : key)
);

const IRR = "project_settings.estimates.currencies.IRR";
const USD = "project_settings.estimates.currencies.USD";

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: translate }) }));
vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));

import type { TTeamDashboard, TTeamFigures } from "./service";
import { TeamDashboardView } from "./view";

const figures = (over: Partial<TTeamFigures> = {}): TTeamFigures => ({
  delivered: 0,
  with_due_date: 0,
  on_time: 0,
  overdue: 0,
  logged_seconds: 0,
  points: { estimated: 0, spent: 0, measured: 0 },
  time: { estimated: 0, spent: 0, measured: 0 },
  cost: [],
  categories: {},
  ...over,
});

const data: TTeamDashboard = {
  from: "2026-11-11",
  to: "2026-12-10",
  overall: { delivered: 8, weeks: [], categories: {} },
  teams: [
    {
      id: "t1",
      name: "Backend",
      member_ids: ["ali", "sara"],
      figures: figures({
        delivered: 8,
        with_due_date: 4,
        on_time: 3,
        overdue: 2,
        logged_seconds: 5400,
        points: { estimated: 20, spent: 26, measured: 5 },
        time: { estimated: 10.5, spent: 8, measured: 2 },
        cost: [
          { currency: "IRR", estimated: 1500000, spent: 1200000, measured: 3 },
          { currency: "USD", estimated: 100, spent: 140, measured: 1 },
        ],
        categories: { Bug: 5, Feature: 3 },
      }),
    },
    { id: "t2", name: "Quality", member_ids: [], figures: figures() },
  ],
  members: [
    { id: "ali", display_name: "ali", avatar_url: "", figures: figures({ delivered: 2 }) },
    { id: "sara", display_name: "sara", avatar_url: "", figures: figures({ delivered: 7 }) },
  ],
  views: { points: "ok", time: "ok", cost: "ok", categories: "ok" },
  logged_time: true,
  category_values: ["Bug", "Feature"],
};

const show = (over: Partial<TTeamDashboard> = {}) =>
  render(<TeamDashboardView data={{ ...data, ...over }} workspaceSlug="acme" />);

const tab = (name: string) => fireEvent.click(screen.getByRole("button", { name: `team_dashboard.tab_${name}` }));
const rowOf = (name: string) => screen.getByRole("row", { name: new RegExp(name) });
const cells = (name: string) =>
  within(rowOf(name))
    .getAllByRole("cell")
    .map((cell) => cell.textContent);
const columns = () => screen.getAllByRole("columnheader").map((head) => head.textContent?.replace(/[↑↓]/g, ""));
const names = () => screen.getAllByRole("rowheader").map((head) => head.textContent?.replace(/[▸▾]/g, ""));

describe("TeamDashboardView", () => {
  it("shows the work of each team with the share on time and a dash for a share of nothing", () => {
    show();

    expect(cells("Backend")).toEqual(["2", "8", "team_dashboard.percent_of:75/4", "2", "1h 30m"]);
    expect(cells("Quality")).toEqual(["0", "0", "—", "0", "0h 0m"]);
  });

  it("keeps the charts above the table whatever view is picked", () => {
    show();
    tab("points");

    const chart = screen.getByRole("region", { name: "team_dashboard.chart_weekly" });
    expect(chart.compareDocumentPosition(screen.getByRole("table")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("drops the logged time column when time cannot be logged", () => {
    show({ logged_time: false });

    expect(columns()).not.toContain("team_dashboard.logged_time");
    expect(cells("Backend")).toHaveLength(4);
  });

  it("opens a team to its members and closes it again", () => {
    show();
    const open = screen.getByRole("button", { name: /Backend/ });
    expect(open.getAttribute("aria-expanded")).toBe("false");

    fireEvent.click(open);
    expect(names()).toEqual(["Backend", "ali", "sara", "Quality"]);

    fireEvent.click(open);
    expect(names()).toEqual(["Backend", "Quality"]);
  });

  it("says so when an opened team has no members", () => {
    show();
    fireEvent.click(screen.getByRole("button", { name: /Quality/ }));

    expect(screen.getByText("team_dashboard.no_members")).toBeTruthy();
  });

  it("keeps the order by name until a column is picked, then sorts teams and members by it", () => {
    show();
    fireEvent.click(screen.getByRole("button", { name: /Backend/ }));
    fireEvent.click(screen.getByRole("button", { name: "team_dashboard.delivered" }));
    expect(names()).toEqual(["Backend", "sara", "ali", "Quality"]);

    fireEvent.click(screen.getByRole("button", { name: /team_dashboard.delivered/ }));
    expect(names()).toEqual(["Quality", "Backend", "ali", "sara"]);
  });

  it("compares estimate with spend and says how many items that covers", () => {
    show();
    tab("points");

    expect(cells("Backend")).toEqual(["20", "26", "+6", "team_dashboard.measured_of:5/8"]);
    // nothing measured must not read as zero effort
    expect(cells("Quality")).toEqual(["—", "—", "—", "team_dashboard.measured_of:0/0"]);

    tab("time");
    expect(cells("Backend")).toEqual(["10.5", "8", "-2.5", "team_dashboard.measured_of:2/8"]);
  });

  it("keeps each currency on its own line", () => {
    show();
    tab("cost");

    expect(cells("Backend")).toEqual([
      // the names cost estimates use
      `1,500,000 ${IRR}100 ${USD}`,
      `1,200,000 ${IRR}140 ${USD}`,
      `-300,000 ${IRR}+40 ${USD}`,
      "team_dashboard.measured_of:3/8team_dashboard.measured_of:1/8",
    ]);
    expect(cells("Quality")).toEqual(["—", "—", "—", "—"]);
  });

  it("counts delivered work per category", () => {
    show();
    tab("categories");

    expect(columns()).toEqual(["team_dashboard.team", "team_dashboard.delivered", "Bug", "Feature"]);
    expect(cells("Backend")).toEqual(["8", "5", "3"]);
    expect(cells("Quality")).toEqual(["0", "0", "0"]);
  });

  it.each(["no_attribute", "not_available"] as const)("explains a view that is %s instead of a table", (state) => {
    show({ views: { ...data.views, cost: state } });
    tab("cost");

    expect(screen.getByText(`team_dashboard.${state}`)).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("points to the Teams page when there are no teams", () => {
    show({ teams: [], members: [] });

    expect(screen.getByRole("link", { name: "team_dashboard.create_team" }).getAttribute("href")).toBe(
      "/acme/teams/teams/"
    );
    expect(screen.queryByRole("table")).toBeNull();
  });
});
