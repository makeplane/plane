/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it, vi } from "vitest";

vi.mock("@plane/services", () => ({
  WorkspaceService: class {
    getEffectiveAccess() {
      return Promise.resolve({ capabilities: {} });
    }
  },
}));

import { capabilityAllowed } from "./use-effective-capabilities";

describe("capabilityAllowed", () => {
  it("follows the server when it answers false", () => {
    expect(capabilityAllowed({ "workspace.invite": false }, "workspace.invite")).toBe(false);
  });

  it("follows the server when it answers true", () => {
    expect(capabilityAllowed({ "workspace.invite": true }, "workspace.invite")).toBe(true);
  });

  it("defers to the existing role checks while the answer is unknown", () => {
    expect(capabilityAllowed(undefined, "workspace.invite")).toBe(true);
  });

  it("defers to the existing role checks for a capability the answer omits", () => {
    expect(capabilityAllowed({ "page.delete": false }, "workspace.invite")).toBe(true);
  });
});
