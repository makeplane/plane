/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EUserPermissions } from "@plane/constants";

const seen = vi.hoisted(() => ({ menu: {} as Record<string, unknown> }));

vi.mock("@/hooks/use-effective-capabilities", async (importOriginal) =>
  (await import("@/helpers/testing/capability-server")).capabilityHooks(await importOriginal())
);
vi.mock("@/hooks/store/user", async () => (await import("@/helpers/testing/capability-server")).userStoreHooks());
vi.mock("@/components/project/use-project-manager-access", async () =>
  (await import("@/helpers/testing/capability-server")).projectManagerAccessHooks()
);
vi.mock("next/navigation", () => ({
  useParams: () => ({ workspaceSlug: "acme", projectId: "p1", cycleId: "c1", moduleId: "m1" }),
}));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/store/use-issues", () => ({
  useIssues: () => ({ issuesFilter: { issueFilters: { displayFilters: {} } } }),
}));
vi.mock("@/hooks/store/use-project", () => ({
  useProject: () => ({
    getProjectIdentifierById: () => "APP",
    getProjectById: () => ({ is_time_tracking_enabled: true }),
  }),
}));
const STATES = [
  { id: "todo", group: "unstarted" },
  { id: "done", group: "completed" },
  { id: "dropped", group: "cancelled" },
];
vi.mock("@/hooks/store/use-project-state", () => ({
  useProjectState: () => ({
    getProjectStateIds: () => STATES.map((state) => state.id),
    getStateById: (id: string) => STATES.find((state) => state.id === id),
  }),
}));
vi.mock("@/components/issues/issue-layouts/quick-action-dropdowns/helper", () => {
  const capture = (props: Record<string, unknown>) => {
    seen.menu = props;
    return [];
  };
  return {
    useProjectIssueMenuItems: capture,
    useCycleIssueMenuItems: capture,
    useModuleIssueMenuItems: capture,
    useAllIssueMenuItems: capture,
    useArchivedIssueMenuItems: capture,
    useWorkItemDetailMenuItems: capture,
    quickActionTriggerGuard: {},
    isNativeQuickActionTrigger: () => true,
    stopQuickActionPropagation: () => {},
  };
});
vi.mock("@/components/issues/archive-issue-modal", () => ({ ArchiveIssueModal: () => null }));
vi.mock("@/components/issues/delete-issue-modal", () => ({ DeleteIssueModal: () => null }));
vi.mock("@/components/issues/issue-modal/modal", () => ({ CreateUpdateIssueModal: () => null }));
vi.mock("@plane/blocks/context-menu", () => ({
  ContextMenu: () => null,
  getRenderableItems: () => [],
  resolveItemVariant: () => "neutral",
}));
// estimate picker and command palette
vi.mock("@plane/blocks/property-select", () => ({
  EstimateSelect: ({ disabled }: { disabled?: boolean }) => (
    <button type="button" disabled={disabled}>
      estimate
    </button>
  ),
}));
vi.mock("@/hooks/store/estimates", () => ({
  useProjectEstimates: () => ({
    currentActiveEstimateIdByProjectId: () => undefined,
    areEstimateEnabledByProjectId: () => true,
    getProjectEstimates: vi.fn(),
    getEstimateById: () => undefined,
  }),
}));
vi.mock("@/hooks/store/estimates/use-estimate", () => ({ useEstimate: () => ({}) }));
vi.mock("@/components/estimates/create/helper", () => ({
  isSummedEstimateType: () => false,
  useCanSumEstimates: () => false,
}));
vi.mock("@/components/estimates/estimate-icon", () => ({ getEstimateIcon: () => () => null }));
vi.mock("@/components/power-k/ui/pages/context-based/work-item/state-menu-item", () => ({
  PowerKProjectStatesMenuItems: ({ states }: { states: { id: string }[] }) => (
    <div data-testid="offered">{states.map((state) => state.id).join(",")}</div>
  ),
}));
vi.mock("cmdk", () => ({
  Command: { Group: ({ children }: { children: React.ReactNode }) => <div>{children}</div> },
}));
// time log
vi.mock("@/hooks/use-time-tracking", () => ({
  useTimeTracking: () => ({ getRunningTimer: () => undefined, pauseTimer: vi.fn(), stopTimer: vi.fn() }),
}));
vi.mock("@/components/time-tracking/use-start-timer", () => ({
  useStartTimer: () => ({ startTimer: vi.fn(), switchTimerDialog: null }),
}));
const entry = (id: string, userId: string) => ({
  id,
  user: { id: userId, display_name: userId },
  duration_seconds: 60,
  description: "",
  created_at: "2026-01-01T00:00:00Z",
});
vi.mock("@/services/time-tracking.service", () => ({
  timeTrackingService: {
    getIssueWorklogs: () =>
      Promise.resolve({
        default_view: "timeline_intervals",
        intervals: [entry("mine", "me"), entry("theirs", "other")],
        completed_duration_seconds: 120,
      }),
  },
}));
vi.mock("@plane/blocks/entity-detail", () => ({
  EntityDetailWidgetSection: (props: { children: React.ReactNode }) => <section>{props.children}</section>,
}));

import type { TIssue } from "@plane/types";
import { EstimateSelect } from "@/components/dropdowns/estimate/estimate-select";
import { AllIssueQuickActions } from "@/components/issues/issue-layouts/quick-action-dropdowns/all-issue";
import { ArchivedIssueQuickActions } from "@/components/issues/issue-layouts/quick-action-dropdowns/archived-issue";
import { CycleIssueQuickActions } from "@/components/issues/issue-layouts/quick-action-dropdowns/cycle-issue";
import { WorkItemDetailQuickActions } from "@/components/issues/issue-layouts/quick-action-dropdowns/issue-detail";
import { ModuleIssueQuickActions } from "@/components/issues/issue-layouts/quick-action-dropdowns/module-issue";
import { ProjectIssueQuickActions } from "@/components/issues/issue-layouts/quick-action-dropdowns/project-issue";
import { PowerKProjectStatesMenu } from "@/components/power-k/ui/pages/context-based/work-item/states-menu";
import { IssueTimeTracking } from "@/components/time-tracking/issue-time-tracking";
import { resetCapabilityDoubles, server, viewer } from "@/helpers/testing/capability-server";

const { MANAGER, GUEST } = EUserPermissions;

const item = { id: "i1", project_id: "p1", state_id: "done", name: "Item" } as TIssue;
const handlers = {
  handleDelete: vi.fn(),
  handleUpdate: vi.fn(),
  handleArchive: vi.fn(),
  handleRestore: vi.fn(),
  handleRemoveFromView: vi.fn(),
};

const MENUS = [
  ["project list", ProjectIssueQuickActions],
  ["cycle list", CycleIssueQuickActions],
  ["module list", ModuleIssueQuickActions],
  ["workspace list", AllIssueQuickActions],
  ["work item page", WorkItemDetailQuickActions],
] as const;

beforeEach(() => {
  resetCapabilityDoubles();
  seen.menu = {};
});

describe.each(MENUS)("work item menu in the %s", (_name, QuickActions) => {
  const open = (props: { readOnly?: boolean } = {}) =>
    render(<QuickActions issue={item} parentRef={{ current: null }} {...handlers} {...props} />);

  it("offers delete to a member the matrix grants it", () => {
    server.capabilities = { "work_item.delete": true };
    open();
    expect(seen.menu.isDeletingAllowed).toBe(true);
  });

  it("hides delete from a manager the matrix refuses", () => {
    viewer.role = MANAGER;
    server.capabilities = { "work_item.delete": false };
    open();
    expect(seen.menu.isDeletingAllowed).toBe(false);
  });

  it("offers archive to a guest the matrix grants it", () => {
    viewer.role = GUEST;
    server.capabilities = { "work_item.archive": true };
    open();
    expect(seen.menu.isArchivingAllowed).toBeTruthy();
  });

  it("hides archive from a member the matrix refuses", () => {
    server.capabilities = { "work_item.archive": false };
    open();
    expect(seen.menu.isArchivingAllowed).toBeFalsy();
  });

  it("grants nothing on a read-only item", () => {
    server.capabilities = { "work_item.delete": true, "work_item.archive": true };
    open({ readOnly: true });
    expect(seen.menu.isDeletingAllowed).toBeFalsy();
    expect(seen.menu.isArchivingAllowed).toBeFalsy();
  });

  it("is as before while the matrix is off", () => {
    server.enabled = false;
    server.capabilities = { "work_item.delete": true, "work_item.archive": false };
    open();
    expect(seen.menu.isDeletingAllowed).toBe(false);
    expect(seen.menu.isArchivingAllowed).toBeTruthy();
  });
});

describe("work item menu in the archive", () => {
  const open = () => render(<ArchivedIssueQuickActions issue={item} parentRef={{ current: null }} {...handlers} />);

  it("offers delete and restore to a role the matrix grants them", () => {
    viewer.role = GUEST;
    server.capabilities = { "work_item.delete": true, "work_item.archive": true };
    open();
    expect(seen.menu.isDeletingAllowed).toBe(true);
    expect(seen.menu.isRestoringAllowed).toBe(true);
  });

  it("hides delete and restore from a manager the matrix refuses", () => {
    viewer.role = MANAGER;
    server.capabilities = { "work_item.delete": false, "work_item.archive": false };
    open();
    expect(seen.menu.isDeletingAllowed).toBe(false);
    expect(seen.menu.isRestoringAllowed).toBe(false);
  });
});

describe("cancelling and estimating", () => {
  const estimatePicker = () => screen.getByRole("button", { name: "estimate" }) as HTMLButtonElement;
  const offered = () => (screen.getByTestId("offered").textContent ?? "").split(",");
  const picker = () => <EstimateSelect projectId="p1" value={null} onChange={vi.fn()} variant="pill-sm" />;

  it("opens to a member the matrix grants it", () => {
    server.capabilities = { "work_item.cancel_estimate": true };
    render(picker());
    render(<PowerKProjectStatesMenu workItemDetails={item} handleSelect={vi.fn()} />);
    expect(estimatePicker().disabled).toBe(false);
    expect(offered()).toContain("dropped");
  });

  it("closes to an admin-level viewer the matrix refuses", () => {
    viewer.role = MANAGER;
    server.capabilities = { "work_item.cancel_estimate": false };
    render(picker());
    render(<PowerKProjectStatesMenu workItemDetails={item} handleSelect={vi.fn()} />);
    expect(estimatePicker().disabled).toBe(true);
    expect(offered()).not.toContain("dropped");
  });
});

describe("deleting time log entries", () => {
  const open = async () => {
    render(<IssueTimeTracking workspaceSlug="acme" projectId="p1" issueId="i1" />);
    await waitFor(() => expect(screen.getByText("other")).toBeTruthy());
  };
  const deleteButtons = () => screen.queryAllByRole("button", { name: "issue.time_log.delete_entry" });

  it("offers every entry to a member granted others' logs", async () => {
    server.capabilities = { "time_log.edit_others": true };
    await open();
    expect(deleteButtons()).toHaveLength(2);
  });

  it("offers only their own entry to a manager refused others' logs", async () => {
    viewer.role = MANAGER;
    server.capabilities = { "time_log.edit_others": false };
    await open();
    expect(deleteButtons()).toHaveLength(1);
  });

  it("is as before while the matrix is off", async () => {
    server.enabled = false;
    await open();
    expect(deleteButtons()).toHaveLength(2);
  });
});
