/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it, vi } from "vitest";
import { WorkspaceAccessService } from "@/services/workspace-access.service";
import { workspaceAccessKey } from "./use-workspace-access";

describe("WorkspaceAccessService.getStatus", () => {
  it("returns the parsed body of the access status endpoint", async () => {
    const service = new WorkspaceAccessService();
    const body = { state: "locked", trial_ends_at: "2026-01-05T00:00:00Z", is_admin: true };
    const get = vi.spyOn(service, "get").mockResolvedValue({ data: body } as never);

    await expect(service.getStatus("acme")).resolves.toEqual(body);
    expect(get).toHaveBeenCalledWith("/api/workspaces/acme/access-status/");
  });
});

describe("workspaceAccessKey", () => {
  it("keys the status by workspace slug", () => {
    expect(workspaceAccessKey("acme")).toEqual(["workspace-access-status", "acme"]);
    expect(workspaceAccessKey("acme")).not.toEqual(workspaceAccessKey("other"));
  });
});
