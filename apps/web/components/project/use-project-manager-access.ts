/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { EUserPermissions } from "@plane/constants";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
// components
import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
// local
import { getProjectManagerAccess, PROJECT_MANAGER_ROLE_FLAG_CODE } from "./project-manager-access.helpers";
import type { TProjectManagerAccess } from "./project-manager-access.helpers";

/** What the current user may do in a project beyond a member. Callers must be observers. */
export const useProjectManagerAccess = (
  workspaceSlug: string | undefined,
  projectId: string | null | undefined
): TProjectManagerAccess => {
  const { getProjectRoleByWorkspaceSlugAndProjectId } = useUserPermissions();
  const { allowed } = useWorkspaceFeatureAccess(workspaceSlug, PROJECT_MANAGER_ROLE_FLAG_CODE);
  const role =
    workspaceSlug && projectId
      ? (getProjectRoleByWorkspaceSlugAndProjectId(workspaceSlug, projectId) as EUserPermissions | undefined)
      : undefined;

  return getProjectManagerAccess(allowed, role ? (Number(role) as EUserPermissions) : undefined);
};
