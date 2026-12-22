/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { act, cleanup, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({
  joined: ["p1", "p2", "p3"],
  allowed: true as boolean | undefined,
  last: undefined as
    | undefined
    | { projectId: string; projects: { id: string; name: string }[]; onProjectChange: (id: string) => void },
}));

vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "acme" }) }));
vi.mock("@/hooks/store/use-project", () => ({
  useProject: () => ({
    joinedProjectIds: state.joined,
    getProjectById: (id: string) => ({ id, name: `Project ${id}`, logo_props: {} }),
  }),
}));
vi.mock("./home-tabs-access", () => ({ useWorkspaceFeatureAccess: () => ({ allowed: state.allowed }) }));
vi.mock("./home-project-report-card", () => ({
  HomeProjectReportCard: (props: NonNullable<typeof state.last>) => {
    state.last = props;
    return <div data-testid="report-card">{props.projectId}</div>;
  },
}));

import { HomeProjectReports } from "./home-project-reports";

describe("HomeProjectReports", () => {
  it("shows one report frame, for the first project", () => {
    render(<HomeProjectReports />);

    expect(screen.getAllByTestId("report-card")).toHaveLength(1);
    expect(screen.getByTestId("report-card").textContent).toBe("p1");
  });

  it("leaves the title to the frame: nothing is drawn outside the report card", () => {
    const { container } = render(<HomeProjectReports />);

    expect(container.querySelector("h2")).toBeNull();
    expect(container.textContent).toBe("p1");
  });

  it("offers every joined project to choose from", () => {
    render(<HomeProjectReports />);

    expect(state.last?.projects).toEqual([
      { id: "p1", name: "Project p1" },
      { id: "p2", name: "Project p2" },
      { id: "p3", name: "Project p3" },
    ]);
  });

  it("shows the report of the chosen project in the same frame", () => {
    render(<HomeProjectReports />);

    act(() => state.last?.onProjectChange("p3"));

    expect(screen.getAllByTestId("report-card")).toHaveLength(1);
    expect(screen.getByTestId("report-card").textContent).toBe("p3");
  });

  it("falls back to the first project when the chosen one is not among the joined ones", () => {
    render(<HomeProjectReports />);

    // a project left since it was chosen: the store no longer lists it
    act(() => state.last?.onProjectChange("left-project"));

    expect(screen.getByTestId("report-card").textContent).toBe("p1");
  });

  it("shows nothing without projects, or while the plan is not known to allow the report", () => {
    state.joined = [];
    render(<HomeProjectReports />);
    expect(screen.queryByTestId("report-card")).toBeNull();
    cleanup();

    state.joined = ["p1"];
    state.allowed = undefined;
    const { container } = render(<HomeProjectReports />);
    expect(container.textContent).toBe("");
    state.allowed = true;
    state.joined = ["p1", "p2", "p3"];
  });
});
