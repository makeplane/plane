/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const access = vi.hoisted(() => ({ canManage: false }));

vi.mock("@/components/project/use-project-manager-access", () => ({
  useProjectManagerAccess: () => ({ isRoleEnabled: true, canManage: access.canManage, isManager: access.canManage }),
}));
vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "acme", projectId: "p1" }) }));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

// estimate picker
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

// command palette states
const STATES = [
  { id: "todo", group: "unstarted" },
  { id: "dropped", group: "cancelled" },
];
vi.mock("@/hooks/store/use-project-state", () => ({
  useProjectState: () => ({
    getProjectStateIds: () => STATES.map((state) => state.id),
    getStateById: (id: string) => STATES.find((state) => state.id === id),
  }),
}));
vi.mock("@/components/power-k/ui/pages/context-based/work-item/state-menu-item", () => ({
  PowerKProjectStatesMenuItems: ({ states }: { states: { id: string }[] }) => (
    <div data-testid="offered">{states.map((state) => state.id).join(",")}</div>
  ),
}));
vi.mock("cmdk", () => ({
  Command: { Group: ({ children }: { children: React.ReactNode }) => <div>{children}</div> },
}));

// module form status
vi.mock("@plane/blocks/select", () => ({
  Select: Object.assign(
    ({ getValues }: { getValues: () => { value: string }[] }) => (
      <div data-testid="offered">
        {getValues()
          .map((option) => option.value)
          .join(",")}
      </div>
    ),
    { Trigger: () => null }
  ),
}));
vi.mock("react-hook-form", () => ({
  Controller: ({ render: renderField }: { render: (args: object) => React.ReactNode }) =>
    renderField({ field: { value: "backlog", onChange: vi.fn() } }),
}));

import type { Control } from "react-hook-form";
import type { IModule, TIssue } from "@plane/types";
import { EstimateSelect } from "@/components/dropdowns/estimate/estimate-select";
import { ModuleStatusSelect } from "@/components/modules/select/status";
import { PowerKProjectStatesMenu } from "@/components/power-k/ui/pages/context-based/work-item/states-menu";

const estimatePicker = () => screen.getByRole("button", { name: "estimate" }) as HTMLButtonElement;
const offered = () => (screen.getByTestId("offered").textContent ?? "").split(",");

describe("what a member is offered", () => {
  beforeEach(() => {
    access.canManage = false;
  });

  it("locks the estimate picker", () => {
    render(<EstimateSelect projectId="p1" value={null} onChange={vi.fn()} variant="pill-sm" />);
    expect(estimatePicker().disabled).toBe(true);
  });

  it("leaves cancelled states out of the command palette", () => {
    const item = { project_id: "p1", state_id: "todo" } as TIssue;
    render(<PowerKProjectStatesMenu workItemDetails={item} handleSelect={vi.fn()} />);
    expect(offered()).toEqual(["todo"]);
  });

  it("leaves cancelled out of the module form", () => {
    render(<ModuleStatusSelect control={{} as Control<IModule>} />);
    expect(offered()).not.toContain("cancelled");
  });
});

describe("what a manager is offered", () => {
  beforeEach(() => {
    access.canManage = true;
  });

  it("opens the estimate picker", () => {
    render(<EstimateSelect projectId="p1" value={null} onChange={vi.fn()} variant="pill-sm" />);
    expect(estimatePicker().disabled).toBe(false);
  });

  it("offers cancelled states and statuses", () => {
    const item = { project_id: "p1", state_id: "todo" } as TIssue;
    render(<PowerKProjectStatesMenu workItemDetails={item} handleSelect={vi.fn()} />);
    expect(offered()).toContain("dropped");
  });
});
