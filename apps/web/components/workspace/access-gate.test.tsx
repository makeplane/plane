/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const access = vi.hoisted(() => ({ isLocked: false, is_admin: true, trial_ends_at: null as string | null }));
const location = vi.hoisted(() => ({ pathname: "/acme/projects/" }));

vi.mock("react-router", () => ({ useLocation: () => location }));
vi.mock("@/hooks/use-workspace-access", () => ({
  useWorkspaceAccess: () => ({
    isLocked: access.isLocked,
    data: {
      state: access.isLocked ? "locked" : "paid",
      is_admin: access.is_admin,
      trial_ends_at: access.trial_ends_at,
    },
  }),
}));
vi.mock("@/components/workspace/access-locked-view", () => ({
  AccessLockedView: () => <div>lockout-view</div>,
}));

import { AccessGate } from "./access-gate";

describe("AccessGate", () => {
  beforeEach(() => {
    access.isLocked = false;
    location.pathname = "/acme/projects/";
  });

  it("renders the page when the workspace is not locked", () => {
    render(
      <AccessGate workspaceSlug="acme">
        <div>page</div>
      </AccessGate>
    );

    expect(screen.getByText("page")).toBeTruthy();
    expect(screen.queryByText("lockout-view")).toBeNull();
  });

  it("replaces a normal page with the lockout view when locked", () => {
    access.isLocked = true;

    render(
      <AccessGate workspaceSlug="acme">
        <div>page</div>
      </AccessGate>
    );

    expect(screen.getByText("lockout-view")).toBeTruthy();
    expect(screen.queryByText("page")).toBeNull();
  });

  it("keeps the billing page reachable while locked", () => {
    access.isLocked = true;
    location.pathname = "/acme/settings/billing/";

    render(
      <AccessGate workspaceSlug="acme">
        <div>billing</div>
      </AccessGate>
    );

    expect(screen.getByText("billing")).toBeTruthy();
    expect(screen.queryByText("lockout-view")).toBeNull();
  });
});
