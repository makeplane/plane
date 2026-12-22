/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SWRConfig } from "swr";
// helpers
import { announceWorkspaceLocked } from "@/helpers/workspace-access";
// services
import { WorkspaceAccessService } from "@/services/workspace-access.service";
import { useWorkspaceAccess } from "./use-workspace-access";

const wrapper = ({ children }: { children: ReactNode }) => (
  <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>{children}</SWRConfig>
);

describe("useWorkspaceAccess when a request reports the workspace locked", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("reads the status again and shows the workspace as locked", async () => {
    const getStatus = vi
      .spyOn(WorkspaceAccessService.prototype, "getStatus")
      .mockResolvedValueOnce({ state: "paid", trial_ends_at: null, is_admin: true })
      .mockResolvedValue({ state: "locked", trial_ends_at: null, is_admin: true });
    const { result } = renderHook(() => useWorkspaceAccess("acme"), { wrapper });
    await waitFor(() => expect(result.current.data?.state).toBe("paid"));

    act(() => {
      announceWorkspaceLocked();
    });

    await waitFor(() => expect(result.current.isLocked).toBe(true));
    expect(getStatus).toHaveBeenCalledTimes(2);
  });
});
