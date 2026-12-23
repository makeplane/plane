/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { FormEvent } from "react";
import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
// ui
import { Button } from "@makeplane/propel/components/button";
import { ExpandableSearch } from "@makeplane/propel/components/expandable-search";
import { Input } from "@makeplane/propel/components/input";
import { TextArea } from "@makeplane/propel/components/text-area";
// components
import { MemberListFiltersDropdown } from "@/components/project/dropdowns/filters/member-list";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUserPermissions } from "@/hooks/store/user";
import { useEffectiveCapabilities } from "@/hooks/use-effective-capabilities";
// services
import { teamService, type TTeamMemberInput, type TWorkspaceRole, type TWorkspaceTeam } from "@/services/team.service";
// local imports
import { describeTeamsError } from "./team-errors";
import { TeamMemberPicker } from "./team-member-picker";
import {
  diffTeamMembers,
  filterMemberIds,
  filterMemberIdsByRole,
  setAssignmentRole,
  toggleAssignment,
} from "./team-members";

type Props = { workspaceSlug: string };

/** Teams of the workspace, built from its members. Each member gets a role from the workspace's roles. */
export const TeamTeamsRoot = observer(function TeamTeamsRoot({ workspaceSlug }: Props) {
  // hooks
  const { allowPermissions } = useUserPermissions();
  const { t } = useTranslation();
  // the words of the Teams errors, in the language of the page
  const errorCopy = { planRestricted: t("team_hub.plan_restricted"), generic: t("team_hub.generic_error") };
  const {
    workspace: { getWorkspaceMemberDetails },
    getMemberIds,
    getUserDetails,
  } = useMember();
  const { hasCapability } = useEffectiveCapabilities(workspaceSlug);
  const canManage = hasCapability(
    "team.manage",
    allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE)
  );
  const memberIds = getMemberIds();
  const {
    data: teams,
    error,
    isLoading,
    mutate,
  } = useSWR<TWorkspaceTeam[]>(workspaceSlug ? ["workspaceTeams", workspaceSlug] : null, () =>
    teamService.listTeams(workspaceSlug)
  );
  // same key as the Roles page, so both share one cached list
  const { data: roles } = useSWR<TWorkspaceRole[]>(workspaceSlug ? ["workspaceRoles", workspaceSlug] : null, () =>
    teamService.listRoles(workspaceSlug)
  );
  const roleOptions = roles ?? [];
  // create form state
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [selected, setSelected] = useState<TTeamMemberInput[]>([]);
  const [memberQuery, setMemberQuery] = useState("");
  const [roleFilters, setRoleFilters] = useState<string[]>([]);
  const [isSaving, setIsSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  // member editing state
  const [editingTeamId, setEditingTeamId] = useState<string | null>(null);
  const [draft, setDraft] = useState<TTeamMemberInput[]>([]);

  const planError = error ? describeTeamsError(error, errorCopy) : null;

  const displayName = (id: string) => getUserDetails(id)?.display_name ?? id;
  // what the member search matches: display name, first and last name, and email
  const searchableText = (id: string) => {
    const user = getUserDetails(id);
    return [user?.display_name, user?.first_name, user?.last_name, user?.email].filter(Boolean).join(" ");
  };
  // workspace role of a member, as the value the role filter uses
  const roleOf = (id: string) => {
    const role = getWorkspaceMemberDetails(id)?.role;
    return role === undefined || role === null ? undefined : String(role);
  };
  const handleRoleFilterUpdate = (role: string) =>
    setRoleFilters((applied) =>
      applied.includes(role) ? applied.filter((item) => item !== role) : [...applied, role]
    );
  const visibleMemberIds = filterMemberIds(
    filterMemberIdsByRole(memberIds, roleFilters, roleOf),
    memberQuery,
    searchableText
  );

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) return;
    setIsSaving(true);
    setFormError(null);
    try {
      await teamService.createTeam(workspaceSlug, {
        name: name.trim(),
        description: description.trim(),
        members: selected,
      });
      setName("");
      setDescription("");
      setSelected([]);
      await mutate();
      setToast({ type: "success", title: t("team_hub.team_created") });
    } catch (err) {
      setFormError(describeTeamsError(err, errorCopy).message);
    } finally {
      setIsSaving(false);
    }
  };

  const startEditMembers = (team: TWorkspaceTeam) => {
    setEditingTeamId(team.id);
    setDraft(team.members.map(({ member_id, role_id }) => ({ member_id, role_id })));
    setFormError(null);
  };

  const handleSaveMembers = async (team: TWorkspaceTeam) => {
    setFormError(null);
    const { toUpsert, toRemove } = diffTeamMembers(team.members, draft);
    try {
      if (toUpsert.length > 0) {
        await teamService.addTeamMembers(workspaceSlug, team.id, toUpsert);
      }
      await Promise.all(toRemove.map((memberId) => teamService.removeTeamMember(workspaceSlug, team.id, memberId)));
      setEditingTeamId(null);
      await mutate();
    } catch (err) {
      setFormError(describeTeamsError(err, errorCopy).message);
      await mutate();
    }
  };

  const handleDelete = async (teamId: string) => {
    setFormError(null);
    try {
      await teamService.deleteTeam(workspaceSlug, teamId);
      await mutate();
    } catch (err) {
      setFormError(describeTeamsError(err, errorCopy).message);
    }
  };

  if (planError?.isPlanRestricted) {
    return <p className="p-6 text-body-sm-regular text-secondary">{planError.message}</p>;
  }

  return (
    // The New team form and the team list sit side by side. Each column keeps its own height (items-start).
    <div className="grid w-full max-w-6xl grid-cols-1 items-start gap-6 p-6 lg:grid-cols-2">
      {canManage && (
        <form onSubmit={handleCreate} className="flex flex-col gap-3 rounded-md border border-subtle p-4">
          <h3 className="text-body-sm-semibold text-primary">{t("team_hub.new_team")}</h3>
          <Input
            size="md"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder={t("team_hub.team_name")}
            maxLength={255}
            required
          />
          <TextArea
            size="md"
            surface="field"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder={t("team_hub.team_description")}
            rows={2}
          />
          <p className="text-body-xs-medium text-tertiary">{t("team_hub.members_and_roles")}</p>
          <div className="flex items-center gap-3">
            <ExpandableSearch
              size="md"
              aria-label={t("team_hub.search_members")}
              clearLabel={t("team_hub.clear")}
              placeholder={t("team_hub.search_members_placeholder")}
              value={memberQuery}
              onValueChange={(value) => setMemberQuery(value)}
            />
            <MemberListFiltersDropdown
              appliedFilters={roleFilters}
              handleUpdate={handleRoleFilterUpdate}
              memberType="workspace"
            />
          </div>
          {visibleMemberIds.length === 0 && (
            <p className="text-body-xs-regular text-tertiary">
              {t("team_hub.no_members_match", { query: memberQuery.trim() })}
            </p>
          )}
          <TeamMemberPicker
            memberIds={visibleMemberIds}
            assignments={selected}
            roles={roleOptions}
            displayName={displayName}
            onToggle={(memberId) => setSelected((list) => toggleAssignment(list, memberId))}
            onRoleChange={(memberId, roleId) => setSelected((list) => setAssignmentRole(list, memberId, roleId))}
          />
          <div className="flex items-center justify-end gap-2">
            {formError && <span className="mr-auto text-body-xs-regular text-danger-primary">{formError}</span>}
            <Button
              type="submit"
              variant="primary"
              size="sm"
              stretch="auto"
              label={t("team_hub.create_team")}
              disabled={isSaving || !name.trim()}
            />
          </div>
        </form>
      )}

      <div className="flex min-w-0 flex-col gap-3">
        {!canManage && formError && <p className="text-body-xs-regular text-danger-primary">{formError}</p>}

        {isLoading && <p className="text-body-sm-regular text-tertiary">{t("team_hub.loading_teams")}</p>}

        {teams && teams.length === 0 && <p className="text-body-sm-regular text-tertiary">{t("team_hub.no_teams")}</p>}

        <ul className="flex flex-col gap-2">
          {(teams ?? []).map((team) => (
            <li key={team.id} className="flex flex-col gap-3 rounded-md border border-subtle p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="flex flex-col gap-1">
                  <span className="text-body-sm-semibold text-primary">{team.name}</span>
                  {team.description && <span className="text-body-xs-regular text-secondary">{team.description}</span>}
                  <span className="text-body-xs-regular text-tertiary">
                    {t("team_hub.member_count", { count: team.members.length })}
                  </span>
                </div>
                {canManage && (
                  <div className="flex shrink-0 gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      stretch="auto"
                      label={t("team_hub.edit_members")}
                      onClick={() => startEditMembers(team)}
                    />
                    <Button
                      variant="secondary"
                      size="sm"
                      stretch="auto"
                      label={t("team_hub.delete")}
                      onClick={() => handleDelete(team.id)}
                    />
                  </div>
                )}
              </div>

              {editingTeamId === team.id ? (
                <div className="flex flex-col gap-2">
                  <TeamMemberPicker
                    memberIds={memberIds}
                    assignments={draft}
                    roles={roleOptions}
                    displayName={displayName}
                    onToggle={(memberId) => setDraft((list) => toggleAssignment(list, memberId))}
                    onRoleChange={(memberId, roleId) => setDraft((list) => setAssignmentRole(list, memberId, roleId))}
                  />
                  <div className="flex justify-end gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      stretch="auto"
                      label={t("team_hub.cancel")}
                      onClick={() => setEditingTeamId(null)}
                    />
                    <Button
                      variant="primary"
                      size="sm"
                      stretch="auto"
                      label={t("team_hub.save_members")}
                      onClick={() => handleSaveMembers(team)}
                    />
                  </div>
                </div>
              ) : (
                team.members.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {team.members.map((member) => (
                      <span
                        key={member.member_id}
                        className="rounded-md bg-layer-1 px-2 py-0.5 text-body-xs-regular text-secondary"
                      >
                        {displayName(member.member_id)}
                        {member.role_title ? ` · ${member.role_title}` : ""}
                      </span>
                    ))}
                  </div>
                )
              )}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
});
