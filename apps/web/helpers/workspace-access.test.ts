/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it, vi } from "vitest";
import { announceWorkspaceLocked, isWorkspaceLockedError, WORKSPACE_LOCKED_EVENT } from "./workspace-access";

describe("isWorkspaceLockedError", () => {
  it("is true for the lockout refusal", () => {
    expect(isWorkspaceLockedError({ response: { status: 403, data: { error_code: "workspace_locked" } } })).toBe(true);
  });

  it("is false for other refusals, failures and non-API errors", () => {
    expect(isWorkspaceLockedError({ response: { status: 403, data: { error_code: "feature_not_in_plan" } } })).toBe(
      false
    );
    expect(isWorkspaceLockedError({ response: { status: 500, data: { error_code: "workspace_locked" } } })).toBe(false);
    expect(isWorkspaceLockedError(new Error("network down"))).toBe(false);
    expect(isWorkspaceLockedError(undefined)).toBe(false);
  });
});

describe("announceWorkspaceLocked", () => {
  it("dispatches the workspace-locked event once", () => {
    const listener = vi.fn();
    window.addEventListener(WORKSPACE_LOCKED_EVENT, listener);

    announceWorkspaceLocked();

    window.removeEventListener(WORKSPACE_LOCKED_EVENT, listener);
    expect(listener).toHaveBeenCalledTimes(1);
  });
});
