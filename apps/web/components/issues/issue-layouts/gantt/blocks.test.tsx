/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { observable, runInAction } from "mobx";
import { afterEach, describe, expect, it, vi } from "vitest";
import { IssueGanttSidebarBlock } from "./blocks";

const selection = observable({ issueId: "" });

vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "workspace" }) }));
vi.mock("@/hooks/store/use-issue-detail", () => ({
  useIssueDetail: () => ({
    issue: { getIssueById: (id: string) => ({ id, name: id, project_id: "project", sequence_id: 1 }) },
    getIsIssuePeeked: (id: string) => selection.issueId === id,
  }),
}));
vi.mock("@/hooks/use-issue-peek-overview-redirection", () => ({
  default: () => ({
    handleRedirection: (_workspace: string, issue: { id: string }) =>
      runInAction(() => {
        selection.issueId = issue.id;
      }),
  }),
}));
vi.mock("@/hooks/use-platform-os", () => ({ usePlatformOS: () => ({ isMobile: false }) }));
vi.mock("@/hooks/store/use-project", () => ({ useProject: () => ({ getProjectIdentifierById: () => "TEST" }) }));
vi.mock("@/hooks/store/use-project-state", () => ({ useProjectState: () => ({}) }));
vi.mock("@/hooks/store/use-issues", () => ({ useIssues: () => ({}) }));
vi.mock("@/hooks/use-issue-layout-store", () => ({ useIssueStoreType: () => undefined }));
vi.mock("@/components/issues/issue-detail/issue-identifier", () => ({ IssueIdentifier: () => null }));
vi.mock("@makeplane/propel/components/tooltip", () => ({
  Tooltip: ({ children }: { children: React.ReactNode }) => children,
}));
vi.mock("../../preview-card", () => ({ WorkItemPreviewCard: () => null }));
vi.mock("../utils", () => ({ getBlockViewDetails: () => ({}) }));

afterEach(cleanup);

describe("timeline peek selection", () => {
  it("moves the current marker to the work item that opened the detail pane", () => {
    render(
      <>
        <IssueGanttSidebarBlock issueId="First work item" />
        <IssueGanttSidebarBlock issueId="Second work item" />
        <button
          type="button"
          onClick={() =>
            runInAction(() => {
              selection.issueId = "";
            })
          }
        >
          Close detail
        </button>
      </>
    );
    const first = screen.getByRole("link", { name: "First work item" });
    const second = screen.getByRole("link", { name: "Second work item" });
    expect(first.hasAttribute("aria-current")).toBe(false);

    fireEvent.click(first);
    expect(first.getAttribute("aria-current")).toBe("true");
    fireEvent.click(second);
    expect(first.hasAttribute("aria-current")).toBe(false);
    expect(second.getAttribute("aria-current")).toBe("true");

    fireEvent.click(screen.getByRole("button", { name: "Close detail" }));
    expect(second.hasAttribute("aria-current")).toBe(false);
  });
});
