/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
// components
import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
// hooks
import { useUserPermissions } from "@/hooks/store/user";

/** Catalogue codes the team dashboard needs: Teams itself, and the dashboard (billing migration 0033). */
const TEAMS_FLAG_CODE = "teams";
const TEAM_DASHBOARD_FLAG_CODE = "team_dashboard";

/** Whether the menu and the rail offer the team dashboard: workspace admins whose plan includes it. */
export const useTeamDashboardAccess = (workspaceSlug: string | undefined): boolean => {
  const { allowPermissions } = useUserPermissions();
  const teams = useWorkspaceFeatureAccess(workspaceSlug, TEAMS_FLAG_CODE);
  const dashboard = useWorkspaceFeatureAccess(workspaceSlug, TEAM_DASHBOARD_FLAG_CODE);
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug);
  return isAdmin && teams.allowed === true && dashboard.allowed === true;
};
