/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it, vi } from "vitest";

vi.mock("@plane/services", () => ({
  WorkspaceService: class {
    getEffectiveAccess = vi.fn();
  },
}));

import { capabilityAllowed } from "./use-effective-capabilities";
import type { TAccessAnswer } from "./use-effective-capabilities";

const answer = (capabilities: Record<string, boolean>, extra: Partial<TAccessAnswer> = {}): TAccessAnswer => ({
  enabled: true,
  capabilities,
  ...extra,
});

describe("capabilityAllowed", () => {
  it("shows a control the matrix grants to a role that does not have it today", () => {
    expect(capabilityAllowed(answer({ "label.manage": true }), "label.manage", false)).toBe(true);
  });

  it("hides a control the matrix refuses to a role that has it today", () => {
    expect(capabilityAllowed(answer({ "label.manage": false }), "label.manage", true)).toBe(false);
  });

  it("keeps today's answer while the matrix is off, whatever the map says", () => {
    const off = answer({ "label.manage": false, "data.export": true }, { enabled: false });
    expect(capabilityAllowed(off, "label.manage", true)).toBe(true);
    expect(capabilityAllowed(off, "data.export", false)).toBe(false);
  });

  it("keeps today's answer until the server has answered", () => {
    expect(capabilityAllowed(undefined, "label.manage", true)).toBe(true);
    expect(capabilityAllowed(undefined, "label.manage", false)).toBe(false);
  });

  it("keeps today's answer for a capability the server does not list", () => {
    expect(capabilityAllowed(answer({}), "label.manage", true)).toBe(true);
  });

  it.each(["work_item.delete", "cycle.delete", "module.delete", "work_item.cancel_estimate", "estimate.manage"])(
    "keeps today's answer for %s while the plan lacks the manager role",
    (code) => {
      const noManager = answer({ [code]: true }, { manager_role_enabled: false });
      expect(capabilityAllowed(noManager, code, false)).toBe(false);
      expect(capabilityAllowed(answer({ [code]: false }, { manager_role_enabled: false }), code, true)).toBe(true);
    }
  );

  it("still follows the matrix for other capabilities while the plan lacks the manager role", () => {
    const noManager = answer({ "work_item.archive": false }, { manager_role_enabled: false });
    expect(capabilityAllowed(noManager, "work_item.archive", true)).toBe(false);
  });
});
