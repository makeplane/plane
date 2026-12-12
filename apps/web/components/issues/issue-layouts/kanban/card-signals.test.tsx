/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import type { TIssue } from "@plane/types";
import { beforeEach, describe, expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({ progressAllowed: true }));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "acme" }) }));
vi.mock("@/components/home/home-tabs-access", () => ({
  useWorkspaceFeatureAccess: () => ({ allowed: state.progressAllowed }),
}));
vi.mock("@/components/time-tracking/work-item-timer-badge", () => ({
  WorkItemTimerBadge: () => <span data-testid="timer" />,
}));
vi.mock("@/components/issues/work-item-blockers/blocked-mark", () => ({
  WorkItemBlockedMark: () => <span data-testid="blocking" />,
}));

import { WorkItemCardSignals } from "./card-signals";

const task: Pick<TIssue, "id" | "progress" | "parent_id"> = { id: "i1", progress: 60, parent_id: null };
const order = () =>
  [...screen.getByTestId("card-signals").querySelectorAll('[data-testid], [role="progressbar"]')].map(
    (element) => element.getAttribute("data-testid") ?? "progress"
  );

describe("signals on a work item card", () => {
  beforeEach(() => {
    state.progressAllowed = true;
  });

  it("orders them by screen edge: progress outermost, then tracking, then blocking", () => {
    render(<WorkItemCardSignals issue={task} />);

    const row = screen.getByTestId("card-signals");
    expect(row.getAttribute("dir")).toBe("ltr");
    expect(order()).toEqual(["blocking", "timer", "progress"]);
  });

  it("says the percentage of the bare progress ring", () => {
    render(<WorkItemCardSignals issue={task} />);

    expect(screen.getByRole("progressbar").getAttribute("aria-label")).toBe("issue.progress.label: 60%");
  });

  it("has no progress ring on a sub-item or without the progress feature", () => {
    const { unmount } = render(<WorkItemCardSignals issue={{ ...task, parent_id: "p1" }} />);
    expect(screen.queryByRole("progressbar")).toBeNull();
    unmount();

    state.progressAllowed = false;
    render(<WorkItemCardSignals issue={task} />);
    expect(screen.queryByRole("progressbar")).toBeNull();
  });
});
