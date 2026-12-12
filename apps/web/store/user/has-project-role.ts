/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { EUserPermissions } from "@plane/constants";

/** Whether a project role is among the allowed ones. A manager goes wherever a member may. */
export const hasProjectRole = (allowed: readonly number[], role: number | undefined): boolean => {
  if (!role) return false;
  if (role === EUserPermissions.MANAGER && allowed.includes(EUserPermissions.MEMBER)) return true;
  return allowed.includes(role);
};
