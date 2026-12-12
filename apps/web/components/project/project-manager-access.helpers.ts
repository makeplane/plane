/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { EUserPermissions } from "@plane/constants";

/** Mirrors PROJECT_MANAGER_ROLE_FLAG_CODE in the API. */
export const PROJECT_MANAGER_ROLE_FLAG_CODE = "project_manager_role";

/**
 * The states or statuses the user may move between. Without the right to cancel, the cancelled ones are
 * left out, and something already cancelled cannot be moved at all.
 */
export const restrictCancelled = <T>(
  options: T[],
  isCancelled: (option: T) => boolean,
  current: T | undefined,
  canManage: boolean
): T[] => {
  if (canManage) return options;
  if (current && isCancelled(current)) return [current];
  return options.filter((option) => !isCancelled(option));
};

export type TProjectManagerAccess = {
  /** Whether the plan has the manager role. False until the flags have loaded. */
  isRoleEnabled: boolean;
  /** May delete, cancel and estimate. Open to everyone who can edit when the plan lacks the role. */
  canManage: boolean;
  /** May do what used to be the admin's alone, such as renaming a work item. */
  isManager: boolean;
};

export const getProjectManagerAccess = (
  flagAllowed: boolean | undefined,
  role: EUserPermissions | undefined
): TProjectManagerAccess => {
  const isAdmin = role === EUserPermissions.ADMIN;
  const isManagingRole = isAdmin || role === EUserPermissions.MANAGER;
  if (flagAllowed === false) return { isRoleEnabled: false, canManage: true, isManager: isAdmin };
  return { isRoleEnabled: flagAllowed === true, canManage: isManagingRole, isManager: isManagingRole };
};
