/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";

/** Catalogue code of the project dashboard flag (registered by billing migration 0030). */
export const PROJECT_DASHBOARD_FLAG_CODE = "project_dashboard";

/** undefined while the workspace's flags load; false when the dashboard is not in its plan. */
export const useProjectDashboardAccess = (workspaceSlug: string | undefined): boolean | undefined =>
  useWorkspaceFeatureAccess(workspaceSlug, PROJECT_DASHBOARD_FLAG_CODE).allowed;
