/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import useSWR from "swr";
// helpers
import { WORKSPACE_LOCKED_EVENT } from "@/helpers/workspace-access";
// services
import { WorkspaceAccessService, type TWorkspaceAccessStatus } from "@/services/workspace-access.service";

const workspaceAccessService = new WorkspaceAccessService();

/** SWR key for a workspace's access status. */
export const workspaceAccessKey = (workspaceSlug: string) => ["workspace-access-status", workspaceSlug] as const;

/** The workspace's access state (trial, paid, free or locked), for deciding whether to show the lockout page. */
export const useWorkspaceAccess = (workspaceSlug: string | undefined) => {
  const { data, error, isLoading, mutate } = useSWR<TWorkspaceAccessStatus>(
    workspaceSlug ? workspaceAccessKey(workspaceSlug) : null,
    () => workspaceAccessService.getStatus(workspaceSlug as string),
    { revalidateOnFocus: false }
  );

  // A request refused with workspace_locked means the workspace was locked during this session:
  // read the status again, which the server computes as locked, so the lockout page replaces the pages.
  useEffect(() => {
    if (!workspaceSlug) return;
    const onLocked = () => {
      void mutate();
    };
    window.addEventListener(WORKSPACE_LOCKED_EVENT, onLocked);
    return () => window.removeEventListener(WORKSPACE_LOCKED_EVENT, onLocked);
  }, [workspaceSlug, mutate]);

  return {
    data,
    error,
    isLoading,
    isLocked: data?.state === "locked",
  };
};
