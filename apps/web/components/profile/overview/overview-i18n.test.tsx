/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { IUserProfileData, IUserStateDistribution } from "@plane/types";

// every key comes back as "T:<key>", so a string that is not a key is a string that will not translate
vi.mock("@plane/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => `T:${key}` }),
}));

const chart = vi.hoisted(() => ({
  pie: undefined as undefined | { data: { name: string }[]; tooltipLabel?: string },
  bar: undefined as undefined | { data: { name: string }[]; bars: { label: string }[] },
}));
vi.mock("@plane/blocks/charts/pie-chart", () => ({
  PieChart: (props: NonNullable<typeof chart.pie>) => {
    chart.pie = props;
    return <div data-testid="pie" />;
  },
}));
vi.mock("@plane/blocks/charts/bar-chart", () => ({
  BarChart: (props: NonNullable<typeof chart.bar>) => {
    chart.bar = props;
    return <div data-testid="bar" />;
  },
}));
vi.mock("@/hooks/store/user", () => ({ useUser: () => ({ data: { id: "me" } }), useUserProfile: () => ({}) }));

import { ProfilePriorityDistribution } from "./priority-distribution";
import { ProfileStateDistribution } from "./state-distribution";
import { ProfileWorkload } from "./workload";

const groups = ["backlog", "unstarted", "started", "completed", "cancelled"] as const;
const stateDistribution = groups.map((state_group, i) => ({
  state_group,
  state_count: i + 1,
})) as IUserStateDistribution[];

const profile = {
  state_distribution: stateDistribution,
  priority_distribution: [
    { priority: "urgent", priority_count: 1 },
    { priority: "high", priority_count: 2 },
    { priority: "medium", priority_count: 3 },
    { priority: "low", priority_count: 4 },
    { priority: null, priority_count: 5 },
  ],
} as unknown as IUserProfileData;

describe("ProfileWorkload", () => {
  it("names the five state groups with translated labels, not English words", () => {
    const { container } = render(<ProfileWorkload stateDistribution={stateDistribution} />);

    const text = container.textContent ?? "";
    for (const word of ["Backlog", "Not started", "Working on", "Completed", "Canceled"]) {
      expect(text).not.toContain(word);
    }
    expect(screen.getByText("T:profile.stats.workload_not_started")).toBeTruthy();
    expect(screen.getByText("T:profile.stats.workload_working_on")).toBeTruthy();
    expect(screen.getByText("T:workspace_projects.state.backlog")).toBeTruthy();
    expect(screen.getByText("T:workspace_projects.state.completed")).toBeTruthy();
    expect(screen.getByText("T:workspace_projects.state.cancelled")).toBeTruthy();
  });
});

describe("ProfileStateDistribution", () => {
  it("translates the legend, the slice names and the tooltip label", () => {
    const { container } = render(
      <ProfileStateDistribution stateDistribution={stateDistribution} userProfile={profile} />
    );

    expect(chart.pie?.data.map((slice) => slice.name)).toEqual(groups.map((g) => `T:workspace_projects.state.${g}`));
    expect(chart.pie?.tooltipLabel).toBe("T:profile.stats.count");
    const text = container.textContent ?? "";
    for (const word of ["Backlog", "Unstarted", "Started", "Completed", "Canceled"]) {
      expect(text).not.toContain(word);
    }
    expect(screen.getByText("T:workspace_projects.state.started")).toBeTruthy();
  });
});

describe("ProfilePriorityDistribution", () => {
  it("translates the priority on the axis and the label of the count", () => {
    render(<ProfilePriorityDistribution userProfile={profile} />);

    expect(chart.bar?.data.map((row) => row.name)).toEqual(["T:urgent", "T:high", "T:medium", "T:low", "T:none"]);
    expect(chart.bar?.bars[0].label).toBe("T:profile.stats.count");
  });
});
