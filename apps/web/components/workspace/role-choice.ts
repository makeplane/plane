/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { EUserPermissions, PROJECT_ROLE } from "@plane/constants";

/**
 * "Manager" in the workspace lists is not a workspace role: the person is a workspace member who starts as
 * manager in the projects they are added to. These turn what a list shows into what is stored, and back.
 */

type TStoredRole = { role: number | string; default_project_manager?: boolean };

export const toRoleChoice = (
  { role, default_project_manager }: TStoredRole,
  isManagerEnabled: boolean
): EUserPermissions => {
  const isDefaultManager = isManagerEnabled && Number(role) === EUserPermissions.MEMBER && default_project_manager;
  return isDefaultManager ? EUserPermissions.MANAGER : (Number(role) as EUserPermissions);
};

export const fromRoleChoice = (choice: number) =>
  choice === EUserPermissions.MANAGER
    ? { role: EUserPermissions.MEMBER, default_project_manager: true }
    : { role: choice as EUserPermissions, default_project_manager: false };

/** The choices the current user may give: up to their own role, and Manager only as a workspace admin. */
export const workspaceRoleChoices = (currentRole: number | string | undefined, isManagerEnabled: boolean) =>
  Object.entries(PROJECT_ROLE)
    .map(([key, label]) => ({ key: Number(key) as EUserPermissions, label }))
    .filter(({ key }) => {
      if (!currentRole) return false;
      if (key === EUserPermissions.MANAGER) return isManagerEnabled && Number(currentRole) === EUserPermissions.ADMIN;
      return Number(currentRole) >= key;
    });
