/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
// services
import type { TWorkspaceRole } from "@/services/team.service";
import { TeamService } from "@/services/team.service";

const teamService = new TeamService();

/** The workspace's job roles (the Teams Roles list). Shares its cache with the Roles page. */
export const useWorkspaceRoles = (workspaceSlug: string | undefined | null) => {
  const { data, error, isLoading } = useSWR<TWorkspaceRole[]>(
    workspaceSlug ? ["workspaceRoles", workspaceSlug] : null,
    () => teamService.listRoles(workspaceSlug as string)
  );

  return { roles: data ?? [], error, isLoading };
};
