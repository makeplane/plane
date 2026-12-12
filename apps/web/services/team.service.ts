/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
// services
import { APIService } from "@/services/api.service";

export type TWorkspaceRole = {
  id: string;
  title: string;
  description: string;
};

/** A member of a team and the role they hold in it. The role is optional. */
export type TTeamMemberInput = {
  member_id: string;
  role_id: string | null;
};

export type TTeamMember = TTeamMemberInput & {
  role_title: string | null;
};

export type TWorkspaceTeam = {
  id: string;
  name: string;
  description: string;
  members: TTeamMember[];
};

export type TRoleInput = { title: string; description: string };
export type TTeamInput = { name: string; description: string; members: TTeamMemberInput[] };

export class TeamService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  listRoles(workspaceSlug: string): Promise<TWorkspaceRole[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/roles/`).then((res) => res?.data);
  }

  createRole(workspaceSlug: string, data: TRoleInput): Promise<TWorkspaceRole> {
    return this.post(`/api/workspaces/${workspaceSlug}/roles/`, data).then((res) => res?.data);
  }

  updateRole(workspaceSlug: string, roleId: string, data: Partial<TRoleInput>): Promise<TWorkspaceRole> {
    return this.patch(`/api/workspaces/${workspaceSlug}/roles/${roleId}/`, data).then((res) => res?.data);
  }

  deleteRole(workspaceSlug: string, roleId: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/roles/${roleId}/`).then(() => undefined);
  }

  listTeams(workspaceSlug: string): Promise<TWorkspaceTeam[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/teams/`).then((res) => res?.data);
  }

  createTeam(workspaceSlug: string, data: TTeamInput): Promise<TWorkspaceTeam> {
    return this.post(`/api/workspaces/${workspaceSlug}/teams/`, data).then((res) => res?.data);
  }

  updateTeam(
    workspaceSlug: string,
    teamId: string,
    data: { name?: string; description?: string }
  ): Promise<TWorkspaceTeam> {
    return this.patch(`/api/workspaces/${workspaceSlug}/teams/${teamId}/`, data).then((res) => res?.data);
  }

  deleteTeam(workspaceSlug: string, teamId: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/teams/${teamId}/`).then(() => undefined);
  }

  /** Adds members to a team, or changes their role when they are already in it. */
  addTeamMembers(workspaceSlug: string, teamId: string, members: TTeamMemberInput[]): Promise<TWorkspaceTeam> {
    return this.post(`/api/workspaces/${workspaceSlug}/teams/${teamId}/members/`, { members }).then((res) => res?.data);
  }

  removeTeamMember(workspaceSlug: string, teamId: string, memberId: string): Promise<TWorkspaceTeam> {
    return this.delete(`/api/workspaces/${workspaceSlug}/teams/${teamId}/members/${memberId}/`).then(
      (res) => res?.data
    );
  }
}

export const teamService = new TeamService();
