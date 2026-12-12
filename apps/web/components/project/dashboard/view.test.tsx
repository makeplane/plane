/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

import type { TProjectDashboard } from "./service";
import { ProjectDashboardView } from "./view";

const data: TProjectDashboard = {
  total: 8,
  backlog: 1,
  unstarted: 2,
  started: 3,
  completed: 2,
  cancelled: 0,
  overdue: 2,
  progress: 25,
  priority: { urgent: 1, high: 1, medium: 0, low: 0, none: 6 },
};

const noop = () => undefined;

/** Text of the box that holds a label and its figure. */
const boxText = (label: string) => {
  const node = screen.getByText(label);
  return (node.closest("li") ?? node.parentElement)?.textContent;
};

describe("ProjectDashboardView", () => {
  it("shows the progress, total, in progress and overdue figures", () => {
    render(<ProjectDashboardView data={data} isLoading={false} onRetry={noop} />);

    expect(boxText("project_dashboard.progress")).toBe("project_dashboard.progress25%");
    expect(boxText("project_dashboard.total")).toBe("project_dashboard.total8");
    expect(boxText("project_dashboard.in_progress")).toBe("project_dashboard.in_progress3");
    expect(boxText("project_dashboard.overdue")).toBe("project_dashboard.overdue2");
  });

  it("lists every state group and priority with its count", () => {
    render(<ProjectDashboardView data={data} isLoading={false} onRetry={noop} />);

    expect(boxText("workspace_projects.state.unstarted")).toBe("workspace_projects.state.unstarted2");
    expect(boxText("workspace_projects.state.cancelled")).toBe("workspace_projects.state.cancelled0");
    expect(boxText("none")).toBe("none6");
    expect(boxText("medium")).toBe("medium0");
  });

  it("shows zeros and says the project is empty instead of drawing charts", () => {
    const empty = { ...data, total: 0, started: 0, overdue: 0, progress: 0 };
    render(<ProjectDashboardView data={empty} isLoading={false} onRetry={noop} />);

    expect(boxText("project_dashboard.progress")).toBe("project_dashboard.progress0%");
    expect(boxText("project_dashboard.total")).toBe("project_dashboard.total0");
    expect(screen.getByText("project_dashboard.empty")).toBeTruthy();
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("offers a retry when loading failed", () => {
    const onRetry = vi.fn();
    render(<ProjectDashboardView isLoading={false} error={{ error: "boom" }} onRetry={onRetry} />);

    expect(screen.getByText("project_dashboard.error")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "project_dashboard.retry" }));

    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("says the plan does not include the dashboard, with no retry", () => {
    render(<ProjectDashboardView isLoading={false} error={{ code: "feature_not_in_plan" }} onRetry={noop} />);

    expect(screen.getByText("project_dashboard.not_in_plan")).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("keeps the message on screen while a background retry is running", () => {
    render(<ProjectDashboardView isLoading error={{ code: "feature_not_in_plan" }} onRetry={noop} />);

    expect(screen.getByText("project_dashboard.not_in_plan")).toBeTruthy();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("shows a loader while the figures are on the way", () => {
    render(<ProjectDashboardView isLoading onRetry={noop} />);

    expect(screen.getByRole("status")).toBeTruthy();
  });
});
