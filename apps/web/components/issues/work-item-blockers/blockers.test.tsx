/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { SWRConfig } from "swr";
import { describe, expect, it, vi } from "vitest";

const blocked = vi.hoisted(() => {
  const api = { id: "b1", name: "Design the API", sequence_id: 7, project_id: "p1", project_identifier: "APP" };
  const ui = { id: "w1", name: "Build the page", sequence_id: 9, project_id: "p1", project_identifier: "APP" };
  return {
    "waiting-1": { blocked_by: [api, { id: null }], blocking: [] },
    "blocker-1": { blocked_by: [], blocking: [ui] },
    "both-1": { blocked_by: [api], blocking: [ui] },
  };
});

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "acme" }) }));
vi.mock("./blocked-work-items.service", () => ({
  BlockedWorkItemsService: class {
    list = () => Promise.resolve(blocked);
  },
}));

import { WorkItemBlockedBy } from "./blocked-by";
import { WorkItemBlockedMark } from "./blocked-mark";

const show = (ui: React.ReactNode) =>
  render(
    <MemoryRouter>
      <SWRConfig value={{ provider: () => new Map() }}>{ui}</SWRConfig>
    </MemoryRouter>
  );

describe("blocked work item", () => {
  it("marks a waiting item with an icon that names its blockers on hover", async () => {
    show(<WorkItemBlockedMark issueId="waiting-1" />);

    const mark = await screen.findByLabelText("issue.blocked.by: APP-7 Design the API, issue.blocked.hidden");
    expect(mark.textContent).toBe("");
  });

  it("marks a blocker with what it is blocking", async () => {
    show(<WorkItemBlockedMark issueId="blocker-1" />);

    const mark = await screen.findByLabelText("issue.blocked.blocking: APP-9 Build the page");
    expect(mark.textContent).toBe("");
    expect(screen.queryByLabelText(/^issue.blocked.by/)).toBeNull();
  });

  it("shows both when an item waits and is waited for", async () => {
    show(<WorkItemBlockedMark issueId="both-1" />);

    expect(await screen.findByLabelText(/^issue.blocked.by/)).toBeTruthy();
    expect(screen.getByLabelText(/^issue.blocked.blocking/)).toBeTruthy();
  });

  it("links to each blocker it may name on the work item page", async () => {
    show(<WorkItemBlockedBy issueId="waiting-1" />);

    const link = await screen.findByRole("link", { name: "APP-7 Design the API" });
    expect(link.getAttribute("href")).toBe("/acme/browse/APP-7/");
    expect(screen.getByText("issue.blocked.hidden")).toBeTruthy();
    expect(screen.getAllByRole("link")).toHaveLength(1);
  });

  it("shows nothing for an item that waits for nothing", async () => {
    const { container } = show(<WorkItemBlockedBy issueId="free-1" />);
    await Promise.resolve();

    expect(container.textContent).toBe("");
  });
});
