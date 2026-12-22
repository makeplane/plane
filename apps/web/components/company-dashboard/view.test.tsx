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

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: translate }) }));
vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));

import type { TCompanyCost, TCompanyDashboard } from "./service";
import { CompanyDashboardView } from "./view";

const data: TCompanyDashboard = {
  days: 30,
  workspaces: [
    { slug: "acme", name: "Acme" },
    { slug: "jadid", name: "Jadid" },
  ],
  excluded_workspaces: [],
  summary: { projects: 2, open: 42, delivered: 18, overdue: 5 },
  trend: [
    { start: "2026-11-11", end: "2026-11-12", delivered: 2, created: 1 },
    { start: "2026-11-13", end: "2026-11-19", delivered: 16, created: 20 },
  ],
  modules: {
    items: [
      {
        id: "m1",
        name: "Checkout",
        project_id: "p1",
        project_name: "Mobile app",
        workspace_slug: "acme",
        is_member: true,
        target_date: "2026-12-05",
        open: 6,
        verdict: "late",
        days: 5,
      },
      {
        id: "m2",
        name: "Reports",
        project_id: "p2",
        project_name: "Website",
        workspace_slug: "jadid",
        is_member: false,
        target_date: "2026-12-22",
        open: 14,
        verdict: "over_pace",
        days: 18,
      },
      {
        id: "m3",
        name: "Search",
        project_id: "p2",
        project_name: "Website",
        workspace_slug: "jadid",
        is_member: false,
        target_date: "2026-12-30",
        open: 4,
        verdict: "nothing_delivered",
        days: 30,
      },
    ],
    total: 3,
    dated: 5,
    undated: 3,
  },
  overdue_age: { week: 4, month: 2, older: 1 },
  planning: { open: 42, without_assignee: 25, without_due_date: 34, estimable: 30, without_estimate: 9 },
  projects: [
    {
      id: "p1",
      name: "Mobile app",
      identifier: "MOB",
      workspace_slug: "acme",
      is_member: true,
      progress: 62,
      open: 14,
      overdue: 4,
      delivered: 7,
      accuracy: { measured: 7, accurate_percent: 57 },
    },
    {
      id: "p2",
      name: "Website",
      identifier: "WEB",
      workspace_slug: "jadid",
      is_member: false,
      progress: 31,
      open: 9,
      overdue: 1,
      delivered: 2,
      accuracy: null,
    },
  ],
  members: [
    {
      id: "u1",
      display_name: "Ali",
      avatar_url: "",
      delivered: 11,
      on_time: 8,
      with_due_date: 10,
      overdue: 1,
      open: 6,
      allocated_percent: 80,
      capacity_hours: 66.67,
      utilization_percent: 70,
      cost: [{ currency: "USD", amount: 1200 }],
      logged_seconds: 167400,
      accuracy: { measured: 11, accurate: 7, over: 3, under: 1 },
    },
    {
      id: "u2",
      display_name: "Sara",
      avatar_url: "",
      delivered: 17,
      on_time: 0,
      with_due_date: 0,
      overdue: 4,
      open: 0,
      allocated_percent: null,
      capacity_hours: null,
      utilization_percent: null,
      cost: null,
      logged_seconds: 43200,
      accuracy: { measured: 0, accurate: 0, over: 0, under: 0 },
    },
  ],
  cost: null,
  columns: { logged_time: true, accuracy: true, cost: false, capacity: false },
};

const cost: TCompanyCost = {
  currencies: [{ currency: "USD", budget: null, actual: 4941.39, unpriced_seconds: 0 }],
  projects: [
    {
      id: "p1",
      name: "Mobile app",
      workspace_slug: "acme",
      currency: "USD",
      budget: null,
      actual: 4941.39,
      used_percent: null,
      unpriced_seconds: 0,
      unvalued_items: 2,
    },
  ],
  trend: [{ start: "2026-11-30", end: "2026-12-06", currency: "USD", actual: 120 }],
  hidden_projects: 1,
};

const show = (changes: Partial<TCompanyDashboard> = {}) =>
  render(<CompanyDashboardView data={{ ...data, ...changes }} />);

const membersTable = () => screen.getByRole("table", { name: "company_dashboard.members" });
const memberNames = () =>
  within(membersTable())
    .getAllByRole("rowheader")
    .map((cell) => cell.textContent);
const openTab = (name: string) => fireEvent.click(screen.getByRole("tab", { name: `company_dashboard.tab_${name}` }));

describe("CompanyDashboardView", () => {
  it("shows the four totals and one pair of bars per week", () => {
    show();

    for (const total of ["42", "18", "5"]) expect(screen.getAllByText(total).length).toBeGreaterThan(0);
    const trend = screen.getByRole("list", { name: "company_dashboard.flow_title" });
    expect(within(trend).getAllByRole("listitem")).toHaveLength(2);
  });

  it("keeps the order of members until a column is picked, then sorts and reverses", () => {
    show();
    openTab("people");
    expect(memberNames()).toEqual(["Ali", "Sara"]);
    const delivered = within(membersTable()).getByRole("button", { name: "company_dashboard.delivered" });

    fireEvent.click(delivered);
    expect(memberNames()).toEqual(["Sara", "Ali"]);
    expect(delivered.closest("th")?.getAttribute("aria-sort")).toBe("descending");

    fireEvent.click(delivered);
    expect(memberNames()).toEqual(["Ali", "Sara"]);
    expect(delivered.closest("th")?.getAttribute("aria-sort")).toBe("ascending");
  });

  it("puts a share next to what it was taken from, and a dash for a share of nothing", () => {
    show();
    openTab("people");
    const [, ali, sara] = within(membersTable()).getAllByRole("row");

    expect(ali.textContent).toContain("company_dashboard.percent_of:80/10");
    expect(ali.textContent).toContain("company_dashboard.percent_of:64/11");
    expect(ali.textContent).toContain("company_dashboard.over_under:3/1");
    expect(ali.textContent).toContain("46h 30m");
    expect(within(sara).getAllByText("—")).toHaveLength(2);
  });

  it("shows a dash for time that could not be logged, apart from a real zero", () => {
    const [ali, sara] = data.members;
    show({
      members: [
        { ...ali, logged_seconds: null },
        { ...sara, logged_seconds: 0 },
      ],
    });
    openTab("people");
    const [, first, second] = within(membersTable()).getAllByRole("row");

    expect(first.textContent).not.toContain("0h 0m");
    expect(within(first).getByText("—")).toBeTruthy();
    expect(second.textContent).toContain("0h 0m");
  });

  it("leaves out the columns that have no source", () => {
    show({ columns: { logged_time: false, accuracy: false, cost: false, capacity: false } });
    openTab("people");

    expect(screen.queryByText("company_dashboard.logged_time")).toBeNull();
    expect(screen.queryByText("company_dashboard.accuracy")).toBeNull();
  });

  it("links only the projects the viewer is in", () => {
    show();

    expect(screen.getByRole("link", { name: "Mobile app" }).getAttribute("href")).toBe("/acme/projects/p1/dashboard/");
    expect(screen.queryByRole("link", { name: "Website" })).toBeNull();
    const projects = screen.getByRole("table", { name: "company_dashboard.projects" });
    expect(within(projects).getByText("Website")).toBeTruthy();
  });

  it("names the workspaces their plan leaves out", () => {
    show({ excluded_workspaces: [{ slug: "old", name: "Old" }] });

    expect(screen.getByText("company_dashboard.excluded:Old")).toBeTruthy();
  });

  it("says there are no projects instead of showing an empty table", () => {
    show({ projects: [] });

    expect(screen.getByText("company_dashboard.no_projects")).toBeTruthy();
    expect(screen.queryByRole("table", { name: "company_dashboard.projects" })).toBeNull();
  });

  it("warns how the member figures are to be read", () => {
    show();
    openTab("people");

    expect(screen.getByText("company_dashboard.footnote")).toBeTruthy();
  });

  it("names both series and says each week's two counts in words", () => {
    show();
    const [first] = within(screen.getByRole("list", { name: "company_dashboard.flow_title" })).getAllByRole("listitem");

    expect(first.textContent).toContain("company_dashboard.created 1");
    expect(first.textContent).toContain("company_dashboard.delivered 2");
    expect(screen.getByRole("list", { name: "company_dashboard.legend" }).textContent).toBe(
      "company_dashboard.createdcompany_dashboard.delivered"
    );
  });

  it("writes the numbers on the bars only while they fit", () => {
    const { container, rerender } = show();
    expect(container.querySelectorAll("[data-bar-value]")).toHaveLength(4);

    const weeks = Array.from({ length: 7 }, (_, index) => ({ ...data.trend[0], end: `2026-11-${10 + index}` }));
    rerender(<CompanyDashboardView data={{ ...data, trend: weeks }} />);
    expect(container.querySelectorAll("[data-bar-value]")).toHaveLength(0);
  });

  it.each([
    [20, 16, "company_dashboard.flow_grew:4"],
    [3, 16, "company_dashboard.flow_shrank:13"],
    [16, 16, "company_dashboard.flow_unchanged"],
  ])("says how the open work changed when %i were created and %i delivered", (created, delivered, sentence) => {
    show({ trend: [{ ...data.trend[0], created, delivered }] });

    expect(screen.getByText(sentence)).toBeTruthy();
  });

  it("says why each module is at risk and links only those of the viewer's projects", () => {
    show();
    const table = screen.getByRole("table", { name: "company_dashboard.risk_title" });
    const [, checkout, reports, search] = within(table).getAllByRole("row");

    expect(checkout.textContent).toContain("company_dashboard.risk_late:5");
    expect(reports.textContent).toContain("company_dashboard.risk_over_pace:18");
    expect(search.textContent).toContain("company_dashboard.risk_nothing:30");
    expect(within(table).getByRole("link", { name: "Checkout" }).getAttribute("href")).toBe(
      "/acme/projects/p1/modules/m1/"
    );
    expect(within(table).queryByRole("link", { name: "Reports" })).toBeNull();
    expect(screen.getByText("company_dashboard.risk_undated:3")).toBeTruthy();
  });

  it("tells an empty list of modules apart from modules that cannot be judged", () => {
    const { rerender } = show({ modules: { items: [], total: 0, dated: 5, undated: 0 } });
    expect(screen.getByText("company_dashboard.risk_none")).toBeTruthy();

    rerender(<CompanyDashboardView data={{ ...data, modules: { items: [], total: 0, dated: 0, undated: 0 } }} />);
    expect(screen.getByText("company_dashboard.risk_no_dates")).toBeTruthy();
    expect(screen.queryByText(/risk_undated/)).toBeNull();
  });

  it("says when only some of the modules are listed", () => {
    show({ modules: { ...data.modules, total: 12 } });

    expect(screen.getByText("company_dashboard.risk_more:3/12")).toBeTruthy();
  });

  it("shows how long the overdue work has been overdue", () => {
    show();
    const card = screen.getByRole("region", { name: "company_dashboard.age_title" });

    expect(card.textContent).toContain("company_dashboard.age_week4");
    expect(card.textContent).toContain("company_dashboard.age_month2");
    expect(card.textContent).toContain("company_dashboard.age_older1");
  });

  it("puts each planning gap next to what it was taken from, and a dash with nothing to count", () => {
    const { rerender } = show();
    const card = () => screen.getByRole("region", { name: "company_dashboard.planning_title" });
    // the percentage, how many items lack it, and out of how many
    for (const share of ["60/25/42", "81/34/42", "30/9/30"])
      expect(card().textContent).toContain(`company_dashboard.planning_share:${share}`);

    rerender(
      <CompanyDashboardView data={{ ...data, planning: { ...data.planning, estimable: 0, without_estimate: 0 } }} />
    );
    expect(within(card()).getByText("—")).toBeTruthy();
  });

  it("marks the three cards that show the present moment", () => {
    show();

    expect(screen.getAllByText("company_dashboard.as_of_now")).toHaveLength(3);
  });

  it("shows the summary cards with the project risk, the open trend, this week's deliveries and the overdue share", () => {
    show();

    // both projects of the fixture have overdue work
    expect(screen.getByRole("img", { name: "company_dashboard.card_at_risk:2" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "company_dashboard.card_open_trend" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "company_dashboard.card_delivered_trend" })).toBeTruthy();
    // 5 of 42 open work items are overdue
    expect(screen.getByText("company_dashboard.card_overdue_share:12")).toBeTruthy();
  });

  it("leaves the cost tab out when the plan has no cost", () => {
    show();

    expect(screen.queryByRole("tab", { name: "company_dashboard.tab_cost" })).toBeNull();
  });

  it("shows the cost tab with the totals, the projects and the weeks when the plan allows it", () => {
    show({ cost });
    openTab("cost");

    expect(screen.getByRole("region", { name: "USD" })).toBeTruthy();
    const projects = screen.getByRole("table", { name: "company_dashboard.projects" });
    expect(within(projects).getByText("Mobile app")).toBeTruthy();
    expect(screen.getByRole("table", { name: "company_dashboard.cost_trend" })).toBeTruthy();
    expect(screen.getByText("company_dashboard.cost_hidden:1")).toBeTruthy();
  });

  it("shows the capacity and cost columns of the people tab only when the report has them", () => {
    show({ columns: { logged_time: true, accuracy: true, cost: true, capacity: true } });
    openTab("people");

    expect(screen.getByRole("button", { name: "company_dashboard.allocated" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "company_dashboard.utilization" })).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "company_dashboard.cost" })).toBeTruthy();
    const [, ali] = within(membersTable()).getAllByRole("row");
    expect(ali.textContent).toContain("80%");
    expect(ali.textContent).toContain("66.67h");
    expect(ali.textContent).toContain("70%");
    expect(ali.textContent).toContain("1,200.00");
  });
});
