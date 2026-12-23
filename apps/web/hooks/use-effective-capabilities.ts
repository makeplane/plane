/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
import type { TEffectiveAccessResponse } from "@plane/types";
import { WorkspaceService } from "@plane/services";

const workspaceService = new WorkspaceService();

export type TAccessAnswer = {
  enabled: boolean;
  manager_role_enabled?: boolean;
  capabilities: Record<string, boolean>;
};

/** Capabilities the server only reads while the plan has the manager role. */
const MANAGER_ROLE_CAPABILITIES = new Set([
  "work_item.delete",
  "work_item.cancel_estimate",
  "cycle.delete",
  "module.delete",
  "estimate.manage",
]);

/**
 * Whether to offer a control. `fallback` is today's role check: it stands while the matrix is off, until the
 * server has answered, and for a rule the server does not read. The server always enforces the real rule.
 */
export const capabilityAllowed = (answer: TAccessAnswer | undefined, code: string, fallback: boolean): boolean => {
  if (!answer?.enabled) return fallback;
  if (answer.manager_role_enabled === false && MANAGER_ROLE_CAPABILITIES.has(code)) return fallback;
  return answer.capabilities[code] ?? fallback;
};

const useAccessAnswer = (key: string[] | null, fetcher: () => Promise<TEffectiveAccessResponse>) => {
  // many rows of a list ask the same question: one request, and no retries for a project the user is not in
  const { data, isLoading } = useSWR<TEffectiveAccessResponse>(key, fetcher, {
    revalidateIfStale: false,
    shouldRetryOnError: false,
  });

  return {
    isLoading,
    accessAnswer: data as TAccessAnswer | undefined,
    hasCapability: (code: string, fallback: boolean): boolean => capabilityAllowed(data, code, fallback),
  };
};

/** The caller's workspace-level capabilities: projects, invitations, teams and exports. */
export const useEffectiveCapabilities = (workspaceSlug: string | undefined) =>
  useAccessAnswer(workspaceSlug ? ["workspace-effective-access", workspaceSlug] : null, () =>
    workspaceService.getEffectiveAccess(workspaceSlug as string)
  );

/** The caller's capabilities in one project, from their project role. */
export const useProjectCapabilities = (workspaceSlug: string | undefined, projectId: string | null | undefined) =>
  useAccessAnswer(workspaceSlug && projectId ? ["project-effective-access", workspaceSlug, projectId] : null, () =>
    workspaceService.getProjectEffectiveAccess(workspaceSlug as string, projectId as string)
  );
