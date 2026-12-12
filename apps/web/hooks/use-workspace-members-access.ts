/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
// hooks
import { useUserPermissions } from "@/hooks/store/user";

/**
 * Who may open the workspace members list, and what they may change there.
 * Guests are refused the list. Only admins may invite members.
 * `isBlocked` stays false until the workspace user info has loaded, as the settings page always did.
 */
export const useWorkspaceMembersAccess = () => {
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const canPerformWorkspaceMemberActions = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.WORKSPACE
  );
  const canPerformWorkspaceAdminActions = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  return {
    isBlocked: !!workspaceUserInfo && !canPerformWorkspaceMemberActions,
    canPerformWorkspaceMemberActions,
    canPerformWorkspaceAdminActions,
  };
};
