/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { SWRConfig } from "swr";
import type { Cache } from "swr";
import { beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.hoisted(() => vi.fn());
const state = vi.hoisted(() => ({ moduleView: true, reportAllowed: true as boolean | undefined }));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("./service", () => ({
  ProjectDashboardService: class {
    retrieve = get;
  },
}));
vi.mock("./accuracy/section", () => ({
  EstimateAccuracySection: ({ projectId }: { projectId: string }) => <div>ACCURACY_{projectId}</div>,
}));
vi.mock("@/hooks/store/use-project", () => ({
  useProject: () => ({ getProjectById: () => ({ module_view: state.moduleView }) }),
}));
vi.mock("@/components/home/home-tabs-access", () => ({
  useWorkspaceFeatureAccess: (_slug: string, code: string) => ({
    isLoading: false,
    allowed: code === "project_report" ? state.reportAllowed : true,
  }),
}));
vi.mock("@/components/home/home-project-report-card", () => ({
  HomeProjectReportCard: ({ projectId, variant }: { projectId: string; variant?: string }) => (
    <div>
      MODULES_{projectId}_{variant}
    </div>
  ),
}));

import { ProjectDashboardRoot } from "./root";

const figures = {
  total: 4,
  backlog: 0,
  unstarted: 3,
  started: 0,
  completed: 1,
  cancelled: 0,
  overdue: 0,
  progress: 25,
  priority: { urgent: 0, high: 0, medium: 0, low: 0, none: 4 },
};

const tree = (projectId: string, cache: Cache) => (
  <SWRConfig value={{ provider: () => cache }}>
    <ProjectDashboardRoot workspaceSlug="acme" projectId={projectId} />
  </SWRConfig>
);

describe("ProjectDashboardRoot", () => {
  beforeEach(() => {
    state.moduleView = true;
    state.reportAllowed = true;
    get.mockReset();
    get.mockResolvedValue(figures);
  });

  it("does not keep showing the previous project's figures while the next one loads", async () => {
    get.mockImplementation((_slug: string, projectId: string) =>
      projectId === "p1" ? Promise.resolve(figures) : new Promise(() => undefined)
    );
    const cache = new Map();
    const { rerender } = render(tree("p1", cache));
    expect(await screen.findByText("25%")).toBeTruthy();

    rerender(tree("p2", cache));

    expect(screen.queryByText("25%")).toBeNull();
    expect(get).toHaveBeenLastCalledWith("acme", "p2");
  });

  /** Loads once into a failure, with retries a few milliseconds apart, and returns the number of requests. */
  const requestsAfterFailure = async (failure: object) => {
    get.mockRejectedValue(failure);
    render(
      <SWRConfig value={{ provider: () => new Map(), errorRetryInterval: 5, errorRetryCount: 3 }}>
        <ProjectDashboardRoot workspaceSlug="acme" projectId="p1" />
      </SWRConfig>
    );
    await new Promise((resolve) => setTimeout(resolve, 300));
    return get.mock.calls.length;
  };

  it("does not ask again when the plan refuses the dashboard", async () => {
    expect(await requestsAfterFailure({ code: "feature_not_in_plan" })).toBe(1);
  });

  it("retries a failure that may pass", async () => {
    expect(await requestsAfterFailure({ error: "boom" })).toBeGreaterThan(1);
  });

  it("adds the estimate accuracy section once the figures are in", async () => {
    render(tree("p1", new Map()));
    expect(screen.queryByText("ACCURACY_p1")).toBeNull();

    expect(await screen.findByText("ACCURACY_p1")).toBeTruthy();
  });

  it("gives the sections under the figures keys of their own", async () => {
    const errors = vi.spyOn(console, "error").mockImplementation(() => undefined);
    render(tree("p1", new Map()));
    await screen.findByText("MODULES_p1_embedded");

    expect(errors.mock.calls.filter(([message]) => String(message).includes("same key"))).toEqual([]);
    errors.mockRestore();
  });

  it("shows the module section under the figures", async () => {
    render(tree("p1", new Map()));

    expect(await screen.findByText("MODULES_p1_embedded")).toBeTruthy();
  });

  it("leaves the module section out when the project has modules switched off", async () => {
    state.moduleView = false;
    render(tree("p1", new Map()));

    expect(await screen.findByText("25%")).toBeTruthy();
    expect(screen.queryByText("MODULES_p1_embedded")).toBeNull();
  });

  it("leaves the module section out when the plan has no module report", async () => {
    state.reportAllowed = false;
    render(tree("p1", new Map()));

    expect(await screen.findByText("25%")).toBeTruthy();
    expect(screen.queryByText("MODULES_p1_embedded")).toBeNull();
  });
});
