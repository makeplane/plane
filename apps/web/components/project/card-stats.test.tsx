/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@plane/i18n", () => ({
  useTranslation: () => ({
    currentLocale: "en",
    t: (key: string, params?: Record<string, number>) => (params ? `${key} ${Object.values(params).join("/")}` : key),
  }),
}));
vi.mock("@makeplane/propel/components/tooltip", () => ({
  Tooltip: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

import { ProjectCardStats } from "./card-stats";

const stats = { id: "p1", total_issues: 8, completed_issues: 2, total_members: 5, total_modules: 3, total_cycles: 4 };

describe("project card statistics", () => {
  it("shows the share of work items done as a progress bar", () => {
    render(<ProjectCardStats stats={stats} showModules showCycles />);

    const bar = screen.getByRole("progressbar");
    expect(bar.getAttribute("aria-valuenow")).toBe("25");
    expect(bar.getAttribute("aria-label")).toBe("home.project_report.work_items_done 2/8");
    expect(screen.getByText("2/8")).toBeTruthy();
  });

  it("counts members, modules and cycles", () => {
    render(<ProjectCardStats stats={stats} showModules showCycles />);

    expect(screen.getByLabelText("members: 5")).toBeTruthy();
    expect(screen.getByLabelText("sidebar.modules: 3")).toBeTruthy();
    expect(screen.getByLabelText("sidebar.cycles: 4")).toBeTruthy();
  });

  it("leaves out modules and cycles the project has turned off", () => {
    render(<ProjectCardStats stats={stats} showModules={false} showCycles={false} />);

    expect(screen.queryByLabelText(/sidebar.modules/)).toBeNull();
    expect(screen.queryByLabelText(/sidebar.cycles/)).toBeNull();
    expect(screen.getByLabelText("members: 5")).toBeTruthy();
  });

  it("shows an empty bar for a project without work items", () => {
    render(<ProjectCardStats stats={{ ...stats, total_issues: 0, completed_issues: 0 }} showModules showCycles />);

    expect(screen.getByRole("progressbar").getAttribute("aria-valuenow")).toBe("0");
    expect(screen.getByText("0/0")).toBeTruthy();
  });

  it("shows placeholders while the numbers load", () => {
    const { container } = render(<ProjectCardStats stats={undefined} showModules showCycles />);

    expect(screen.queryByRole("progressbar")).toBeNull();
    expect(container.querySelectorAll("[data-loading]").length).toBeGreaterThan(0);
  });
});
