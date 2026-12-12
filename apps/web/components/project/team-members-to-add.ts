/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * What applying the ticks would do: ticked members who are not in the project are added, unticked members who
 * are in it are removed. A member listed twice is returned once.
 */
export const teamChanges = (
  teamMemberIds: string[],
  isProjectMember: (memberId: string) => boolean,
  unticked: ReadonlySet<string>
): { toAdd: string[]; toRemove: string[] } => {
  const ids = [...new Set(teamMemberIds)];
  return {
    toAdd: ids.filter((id) => !isProjectMember(id) && !unticked.has(id)),
    toRemove: ids.filter((id) => isProjectMember(id) && unticked.has(id)),
  };
};

/**
 * The project role a team member is added with: their workspace role, but never above the role of the
 * person adding them. Role values are the numeric permission levels (guest 5, member 15, admin 20).
 */
export const projectRoleForWorkspaceMember = (workspaceRole: number, currentProjectRole: number): number =>
  Math.min(workspaceRole, currentProjectRole);
