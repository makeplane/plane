/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
// services
import { WorkspaceAccessService, type TWorkspaceAccessStatus } from "@/services/workspace-access.service";

const workspaceAccessService = new WorkspaceAccessService();

/** SWR key for a workspace's access status. */
export const workspaceAccessKey = (workspaceSlug: string) => ["workspace-access-status", workspaceSlug] as const;

/** The workspace's access state (trial, paid, free or locked), for deciding whether to show the lockout page. */
export const useWorkspaceAccess = (workspaceSlug: string | undefined) => {
  const { data, error, isLoading } = useSWR<TWorkspaceAccessStatus>(
    workspaceSlug ? workspaceAccessKey(workspaceSlug) : null,
    () => workspaceAccessService.getStatus(workspaceSlug as string),
    { revalidateOnFocus: false }
  );

  return {
    data,
    error,
    isLoading,
    isLocked: data?.state === "locked",
  };
};
