/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * Controls whose server rule is more than one capability. Each mirrors the API, and each returns today's
 * answer while the role access matrix is off.
 */

import { EUserPermissions } from "@plane/constants";
import { capabilityAllowed } from "@/hooks/use-effective-capabilities";
import type { TAccessAnswer } from "@/hooks/use-effective-capabilities";

type TIntakeViewer = { isManager: boolean; isCreator: boolean };

/**
 * Accepting, declining, snoozing and marking a duplicate. Today they are shown to everyone who can edit and a
 * click explains the refusal; with the matrix on they are hidden instead. The server asks for a manager or the
 * creator on top of `intake.decide`.
 */
export const intakeDecision = (answer: TAccessAnswer | undefined, { isManager, isCreator }: TIntakeViewer) => {
  if (!answer?.enabled) return { isShown: true, isPermitted: isManager };
  const allowed = capabilityAllowed(answer, "intake.decide", isManager) && (isManager || isCreator);
  return { isShown: allowed, isPermitted: allowed };
};

export const canDeleteIntakeItem = (answer: TAccessAnswer | undefined, { isManager, isCreator }: TIntakeViewer) => {
  if (!answer?.enabled) return isManager || isCreator;
  return (
    capabilityAllowed(answer, "intake.decide", isManager) ||
    (isCreator && capabilityAllowed(answer, "intake.withdraw_own", true))
  );
};

/** Today every entry offers delete; the server keeps it to the owner and to `time_log.edit_others`. */
export const canDeleteTimeLog = (answer: TAccessAnswer | undefined, isOwnLog: boolean): boolean => {
  if (!answer?.enabled) return true;
  return isOwnLog || capabilityAllowed(answer, "time_log.edit_others", false);
};

const PROJECT_ROLES_DESCENDING = [
  EUserPermissions.ADMIN,
  EUserPermissions.MANAGER,
  EUserPermissions.MEMBER,
  EUserPermissions.GUEST,
];

/** Whether someone with `ownRole` may add or remove a member with `role`: only an admin reaches their own. */
export const isAssignableProjectRole = (
  role: number,
  ownRole: number | undefined,
  isManagerRoleEnabled: boolean
): boolean => {
  if (!ownRole) return false;
  if (ownRole === EUserPermissions.ADMIN) return true;
  const own = ownRole === EUserPermissions.MANAGER && !isManagerRoleEnabled ? EUserPermissions.MEMBER : ownRole;
  return role < own;
};

export const maxAssignableProjectRole = (ownRole: number | undefined, isManagerRoleEnabled: boolean) =>
  PROJECT_ROLES_DESCENDING.find(
    (role) =>
      (isManagerRoleEnabled || role !== EUserPermissions.MANAGER) &&
      isAssignableProjectRole(role, ownRole, isManagerRoleEnabled)
  );

export const canRemoveProjectMember = (
  isGranted: boolean,
  rule: { ownRole: number | undefined; targetRole: number; isManagerRoleEnabled: boolean }
): boolean => isGranted && isAssignableProjectRole(rule.targetRole, rule.ownRole, rule.isManagerRoleEnabled);
