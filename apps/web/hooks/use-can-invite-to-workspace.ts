/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useUserPermissions } from "@/hooks/store/user";
import { useEffectiveCapabilities } from "@/hooks/use-effective-capabilities";

/** Inviting is the admin's unless the matrix says more. The server never lets a workspace guest invite. */
export const useCanInviteToWorkspace = (workspaceSlug: string | undefined): boolean => {
  const { allowPermissions } = useUserPermissions();
  const { hasCapability } = useEffectiveCapabilities(workspaceSlug);
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug);
  const isMember = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.WORKSPACE,
    workspaceSlug
  );
  return isMember && hasCapability("workspace.invite", isAdmin);
};
