/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EUserPermissions } from "@plane/constants";

const seen = vi.hoisted(() => ({
  states: {} as Record<string, unknown>,
  estimates: {} as Record<string, unknown>,
}));

vi.mock("@/hooks/use-effective-capabilities", async (importOriginal) =>
  (await import("@/helpers/testing/capability-server")).capabilityHooks(await importOriginal())
);
vi.mock("@/hooks/store/user", async () => (await import("@/helpers/testing/capability-server")).userStoreHooks());
vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "acme", projectId: "p1" }) }));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/store/use-project", () => ({ useProject: () => ({ currentProjectDetails: { name: "App" } }) }));
vi.mock("@/components/auth-screens/not-authorized-view", () => ({
  NotAuthorizedView: () => <div>not authorized</div>,
}));
vi.mock("@/components/core/page-title", () => ({ PageHead: () => null }));
vi.mock("@/components/settings/content-wrapper", () => ({
  SettingsContentWrapper: (props: { children: React.ReactNode }) => <main>{props.children}</main>,
}));
vi.mock("@/components/settings/heading", () => ({ SettingsHeading: () => null }));
// labels
vi.mock("@/hooks/store/use-label", () => ({
  useLabel: () => ({ projectLabels: [{ id: "l1" }], projectLabelsTree: [] }),
}));
vi.mock("@/components/labels/create-update-label-inline", () => ({ CreateUpdateLabelInline: () => null }));
vi.mock("@/components/labels/delete-label-modal", () => ({ DeleteLabelModal: () => null }));
vi.mock("@/components/labels/project-setting-label-group", () => ({ ProjectSettingLabelGroup: () => null }));
vi.mock("@/components/labels/project-setting-label-item", () => ({ ProjectSettingLabelItem: () => null }));
// states
vi.mock("@/hooks/store/use-project-state", () => ({
  useProjectState: () => ({ groupedProjectStates: {}, fetchProjectStates: vi.fn() }),
}));
vi.mock("@/components/project-states/group-list", () => ({
  GroupList: (props: Record<string, unknown>) => {
    seen.states = props;
    return null;
  },
}));
vi.mock("@/components/project-states/loader", () => ({ ProjectStateLoader: () => null }));
// estimates
vi.mock("@/components/estimates", () => ({
  EstimateRoot: (props: Record<string, unknown>) => {
    seen.estimates = props;
    return null;
  },
}));
vi.mock("@/app/(all)/[workspaceSlug]/(settings)/settings/projects/[projectId]/labels/header", () => ({
  LabelsProjectSettingsHeader: () => null,
}));
vi.mock("@/app/(all)/[workspaceSlug]/(settings)/settings/projects/[projectId]/states/header", () => ({
  StatesProjectSettingsHeader: () => null,
}));
vi.mock("@/app/(all)/[workspaceSlug]/(settings)/settings/projects/[projectId]/estimates/header", () => ({
  EstimatesProjectSettingsHeader: () => null,
}));

import EstimatesSettingsPage from "@/app/(all)/[workspaceSlug]/(settings)/settings/projects/[projectId]/estimates/page";
import LabelsSettingsPage from "@/app/(all)/[workspaceSlug]/(settings)/settings/projects/[projectId]/labels/page";
import StatesSettingsPage from "@/app/(all)/[workspaceSlug]/(settings)/settings/projects/[projectId]/states/page";
import { resetCapabilityDoubles, server, viewer } from "@/helpers/testing/capability-server";

const { ADMIN, MEMBER, GUEST } = EUserPermissions;
const pageProps = { params: { workspaceSlug: "acme", projectId: "p1" } } as never;
const refused = () => screen.queryByText("not authorized") !== null;
const addLabel = () => screen.queryByRole("button", { name: "common.add_label" });

beforeEach(() => {
  resetCapabilityDoubles();
  seen.states = {};
  seen.estimates = {};
});

describe("label settings", () => {
  it("lets a member the matrix grants it add labels", () => {
    server.capabilities = { "label.manage": true };
    render(<LabelsSettingsPage />);
    expect(addLabel()).not.toBeNull();
  });

  it("opens to a guest the matrix grants it", () => {
    viewer.role = GUEST;
    server.capabilities = { "label.manage": true };
    render(<LabelsSettingsPage />);
    expect(refused()).toBe(false);
  });

  it("keeps the controls from an admin the matrix refuses", () => {
    viewer.role = ADMIN;
    server.capabilities = { "label.manage": false };
    render(<LabelsSettingsPage />);
    expect(addLabel()).toBeNull();
  });

  it("is as before while the matrix is off", () => {
    server.enabled = false;
    server.capabilities = { "label.manage": true };
    render(<LabelsSettingsPage />);
    expect(refused()).toBe(false);
    expect(addLabel()).toBeNull();
  });
});

describe("state settings", () => {
  it("lets a member the matrix grants it edit states", () => {
    server.capabilities = { "state.manage": true };
    render(<StatesSettingsPage {...(pageProps as object as React.ComponentProps<typeof StatesSettingsPage>)} />);
    expect(seen.states.isEditable).toBe(true);
  });

  it("opens to a guest the matrix grants it", () => {
    viewer.role = GUEST;
    server.capabilities = { "state.manage": true };
    render(<StatesSettingsPage {...(pageProps as object as React.ComponentProps<typeof StatesSettingsPage>)} />);
    expect(refused()).toBe(false);
  });

  it("keeps the controls from an admin the matrix refuses", () => {
    viewer.role = ADMIN;
    server.capabilities = { "state.manage": false };
    render(<StatesSettingsPage {...(pageProps as object as React.ComponentProps<typeof StatesSettingsPage>)} />);
    expect(seen.states.isEditable).toBe(false);
  });
});

describe("estimate settings", () => {
  const open = () =>
    render(<EstimatesSettingsPage {...(pageProps as object as React.ComponentProps<typeof EstimatesSettingsPage>)} />);

  it("opens to a member the matrix grants it, without the project switch", () => {
    server.capabilities = { "estimate.manage": true };
    open();
    expect(seen.estimates.isAdmin).toBe(true);
    expect(seen.estimates.canToggleEstimates).toBe(false);
  });

  it("closes to an admin the matrix refuses", () => {
    viewer.role = ADMIN;
    server.capabilities = { "estimate.manage": false };
    open();
    expect(refused()).toBe(true);
  });

  it("is as before while the matrix is off", () => {
    server.enabled = false;
    viewer.role = MEMBER;
    server.capabilities = { "estimate.manage": true };
    open();
    expect(refused()).toBe(true);
  });
});
