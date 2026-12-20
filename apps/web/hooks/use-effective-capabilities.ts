/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
import type { TEffectiveAccessResponse } from "@plane/types";
import { WorkspaceService } from "@plane/services";

const workspaceService = new WorkspaceService();

/**
 * Whether a capability is allowed, given the server's answer. Until the answer arrives, or when there is
 * none, the caller keeps the existing role checks: the server always enforces the real rule.
 */
export const capabilityAllowed = (capabilities: Record<string, boolean> | undefined, code: string): boolean =>
  capabilities?.[code] ?? true;

/**
 * The caller's workspace-level capabilities, for hiding controls the server would refuse.
 * This answers for the workspace role only; project-level controls need a project-scoped answer.
 */
export const useEffectiveCapabilities = (workspaceSlug: string | undefined) => {
  const { data, isLoading } = useSWR<TEffectiveAccessResponse>(
    workspaceSlug ? ["workspace-effective-access", workspaceSlug] : null,
    () => workspaceService.getEffectiveAccess(workspaceSlug as string)
  );

  return {
    isLoading,
    hasCapability: (code: string): boolean => capabilityAllowed(data?.capabilities, code),
  };
};
