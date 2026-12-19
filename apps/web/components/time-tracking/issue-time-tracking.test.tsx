/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({
  project: { is_time_tracking_enabled: true } as { is_time_tracking_enabled?: boolean } | undefined,
  fetched: vi.fn(),
}));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/store/use-project", () => ({ useProject: () => ({ getProjectById: () => state.project }) }));
vi.mock("@/hooks/use-time-tracking", () => ({
  useTimeTracking: () => ({ getRunningTimer: () => undefined, pauseTimer: vi.fn(), stopTimer: vi.fn() }),
}));
vi.mock("./use-start-timer", () => ({ useStartTimer: () => ({ startTimer: vi.fn(), switchTimerDialog: null }) }));
vi.mock("@/services/time-tracking.service", () => ({
  timeTrackingService: {
    getIssueWorklogs: (...args: unknown[]) => {
      state.fetched(...args);
      return Promise.resolve({ entries: [], completed_duration_seconds: 0 });
    },
  },
}));
vi.mock("@plane/blocks/entity-detail", () => ({
  EntityDetailWidgetSection: (props: { leading?: React.ReactNode; title: string; actions?: React.ReactNode }) => (
    <section>
      {props.leading}
      <h3>{props.title}</h3>
      {props.actions}
    </section>
  ),
}));

import { IssueTimeTracking } from "./issue-time-tracking";

const show = () =>
  render(
    <IssueTimeTracking
      workspaceSlug="acme"
      projectId="p1"
      issueId="i1"
      leading={<span data-testid="identifier">APP-1</span>}
    />
  );

describe("time tracking row of a work item", () => {
  beforeEach(() => {
    state.project = { is_time_tracking_enabled: true };
    state.fetched.mockClear();
  });

  it("shows the timer and log buttons while the project has time tracking on", () => {
    show();

    expect(screen.getByText("time_tracking")).toBeTruthy();
    expect(screen.getByText("issue.time_log.start")).toBeTruthy();
    expect(screen.getByTestId("identifier")).toBeTruthy();
  });

  it("keeps only the identifier when the project has time tracking off", () => {
    state.project = { is_time_tracking_enabled: false };
    show();

    expect(screen.queryByText("time_tracking")).toBeNull();
    expect(screen.queryByText("issue.time_log.start")).toBeNull();
    expect(screen.getByTestId("identifier")).toBeTruthy();
    expect(state.fetched).not.toHaveBeenCalled();
  });

  it("shows nothing but the identifier while the project is not loaded", () => {
    state.project = undefined;
    show();

    expect(screen.queryByText("time_tracking")).toBeNull();
    expect(screen.getByTestId("identifier")).toBeTruthy();
  });
});
