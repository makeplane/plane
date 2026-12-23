/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { EUserPermissions, PROJECT_ROLE } from "@plane/constants";
import { setToast } from "@plane/blocks/toast";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
// components
import { describeTeamsError } from "@/components/teams/team-errors";
import { toRoleChoice } from "@/components/workspace/role-choice";
// helpers
import { isAssignableProjectRole, maxAssignableProjectRole } from "@/helpers/capability-rules";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser, useUserPermissions } from "@/hooks/store/user";
import { useProjectCapabilities } from "@/hooks/use-effective-capabilities";
// services
import { teamService, type TWorkspaceTeam } from "@/services/team.service";
// local imports
import { isRateRefusal, withRateAnswers, type TRateAnswers, type TRateRefusal } from "./rate-required/helper";
import { RateRequiredList } from "./rate-required/list";
import { projectRoleForWorkspaceMember, teamChanges } from "./team-members-to-add";
import { useProjectManagerAccess } from "./use-project-manager-access";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  projectId: string;
  workspaceSlug: string;
};

const people = (count: number) => (count === 1 ? "member" : "members");

/** The button says exactly what pressing it will do. */
const applyLabel = (added: number, removed: number): string => {
  if (added && removed) return `Apply: add ${added}, remove ${removed}`;
  if (added) return `Add ${added} ${people(added)}`;
  if (removed) return `Remove ${removed} ${people(removed)}`;
  return "No changes";
};

/** Chooses which members of a workspace team are in the project: adds the ticked, removes the unticked. */
export const AddTeamToProjectModal = observer(function AddTeamToProjectModal(props: Props) {
  const { isOpen, onClose, projectId, workspaceSlug } = props;
  // state
  const [selectedTeamId, setSelectedTeamId] = useState("");
  const [unticked, setUnticked] = useState<ReadonlySet<string>>(new Set());
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [refusal, setRefusal] = useState<TRateRefusal | null>(null);
  const [answers, setAnswers] = useState<TRateAnswers>({});
  // store hooks
  const {
    project: { getProjectMemberDetails, bulkAddMembersToProject, removeMemberFromProject },
    workspace: { getWorkspaceMemberDetails },
  } = useMember();
  const { getProjectRoleByWorkspaceSlugAndProjectId } = useUserPermissions();
  const { data: currentUser } = useUser();
  const { isRoleEnabled } = useProjectManagerAccess(workspaceSlug, projectId);
  const { accessAnswer } = useProjectCapabilities(workspaceSlug, projectId);
  // teams, fetched only while the dialog is open
  const {
    data: teams,
    error: teamsError,
    isLoading,
  } = useSWR<TWorkspaceTeam[]>(isOpen && workspaceSlug ? ["workspaceTeams", workspaceSlug] : null, () =>
    teamService.listTeams(workspaceSlug)
  );
  // derived values
  const selectedTeam = teams?.find((team) => team.id === selectedTeamId) ?? null;
  const currentProjectRole = getProjectRoleByWorkspaceSlugAndProjectId(workspaceSlug, projectId);
  const isProjectMember = (memberId: string) => {
    const details = getProjectMemberDetails(memberId, projectId);
    return !!(details?.member.id && details?.original_role);
  };
  // someone managing members without being admin hands out and removes only roles below their own
  const isBelowOwnOnly = !!accessAnswer?.enabled && Number(currentProjectRole) !== EUserPermissions.ADMIN;
  const ceiling = isBelowOwnOnly
    ? maxAssignableProjectRole(Number(currentProjectRole), isRoleEnabled)
    : currentProjectRole;
  // a workspace admin takes no role lower than admin, so only a project admin can add one
  const isOutOfReach = (memberId: string) =>
    isBelowOwnOnly &&
    !isProjectMember(memberId) &&
    Number(getWorkspaceMemberDetails(memberId)?.role) === EUserPermissions.ADMIN;
  const roleOf = (memberId: string) =>
    projectRoleForWorkspaceMember(
      toRoleChoice(getWorkspaceMemberDetails(memberId) ?? { role: EUserPermissions.MEMBER }, isRoleEnabled),
      Number(ceiling ?? EUserPermissions.GUEST)
    );
  const nameOf = (memberId: string) => getWorkspaceMemberDetails(memberId)?.member.display_name ?? memberId;

  const memberIds = [...new Set(selectedTeam?.members.map((member) => member.member_id) ?? [])];
  const { toAdd, toRemove } = teamChanges(
    memberIds.filter((memberId) => !isOutOfReach(memberId)),
    isProjectMember,
    unticked
  );
  // the server refuses removing yourself or someone with a higher role than yours
  const myRole =
    (currentUser && getProjectMemberDetails(currentUser.id, projectId)?.original_role) ?? currentProjectRole;
  const isLocked = (memberId: string) =>
    isProjectMember(memberId) &&
    (memberId === currentUser?.id ||
      Number(getProjectMemberDetails(memberId, projectId)?.original_role) > Number(myRole) ||
      (isBelowOwnOnly &&
        !isAssignableProjectRole(
          Number(getProjectMemberDetails(memberId, projectId)?.original_role),
          Number(myRole),
          isRoleEnabled
        )));
  const statusOf = (memberId: string) => {
    if (isProjectMember(memberId)) {
      if (isLocked(memberId)) return "In project, cannot be removed here";
      return unticked.has(memberId) ? "Will be removed" : "In project";
    }
    return unticked.has(memberId) || isOutOfReach(memberId)
      ? "Not added"
      : `Will be added as ${PROJECT_ROLE[roleOf(memberId) as keyof typeof PROJECT_ROLE]}`;
  };

  const toggle = (memberId: string) =>
    setUnticked((current) => {
      const next = new Set(current);
      if (!next.delete(memberId)) next.add(memberId);
      return next;
    });

  const selectTeam = (teamId: string) => {
    setSelectedTeamId(teamId);
    setUnticked(new Set());
    setRefusal(null);
    setAnswers({});
  };

  const handleClose = () => {
    selectTeam("");
    onClose();
  };

  const handleApply = async () => {
    if (!selectedTeam || toAdd.length + toRemove.length === 0 || isSubmitting) return;
    setIsSubmitting(true);
    // the additions go first: while they wait for rates, nobody is removed either
    const added = await Promise.allSettled(
      toAdd.length
        ? [
            bulkAddMembersToProject(workspaceSlug, projectId, {
              members: withRateAnswers(
                toAdd.map((memberId) => ({ member_id: memberId, role: roleOf(memberId) })),
                answers
              ),
            }),
          ]
        : []
    );
    const rateRefusal = added.find((result) => result.status === "rejected" && isRateRefusal(result.reason));
    if (rateRefusal?.status === "rejected") {
      setRefusal(rateRefusal.reason as TRateRefusal);
      setIsSubmitting(false);
      return;
    }
    const removed = await Promise.allSettled(
      toRemove.map((memberId) => removeMemberFromProject(workspaceSlug, projectId, memberId))
    );
    const results = [...added, ...removed];
    setIsSubmitting(false);
    const failed = results.find((result) => result.status === "rejected");
    if (failed) {
      // the project member service rejects with the response body itself, not with the request error
      const serverError = (failed.reason as { error?: string } | undefined)?.error;
      setToast({
        title: "Not every change could be made",
        type: "error",
        message: serverError ?? describeTeamsError(failed.reason).message,
      });
      return;
    }
    setToast({
      title: "Success!",
      type: "success",
      message: `${selectedTeam.name}: added ${toAdd.length}, removed ${toRemove.length}.`,
    });
    handleClose();
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) handleClose();
      }}
    >
      <DialogContent size="md">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>Add or manage a team</DialogTitle>
              <DialogDescription>
                Pick a team, then tick who should be in this project and untick who should not. New members get their
                workspace role{isBelowOwnOnly ? "." : ", up to your own project role."}
              </DialogDescription>
            </DialogHeading>
          </DialogHeader>
          <DialogBody>
            <div className="flex flex-col gap-3">
              {teamsError && (
                <p className="text-body-xs-regular text-danger-primary">{describeTeamsError(teamsError).message}</p>
              )}
              {isLoading && <p className="text-body-sm-regular text-tertiary">Loading teams…</p>}
              {teams && teams.length === 0 && (
                <p className="text-body-sm-regular text-tertiary">No teams yet. Create one under Teams first.</p>
              )}
              {teams && teams.length > 0 && (
                <>
                  <label className="flex flex-col gap-1 text-body-xs-medium text-secondary">
                    Team
                    <select
                      value={selectedTeamId}
                      onChange={(event) => selectTeam(event.target.value)}
                      className="rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary"
                    >
                      <option value="">Select a team</option>
                      {teams.map((team) => (
                        <option key={team.id} value={team.id}>
                          {team.name} ({team.members.length})
                        </option>
                      ))}
                    </select>
                  </label>
                  {selectedTeam && (
                    <ul className="flex max-h-64 flex-col gap-1 overflow-y-auto">
                      {memberIds.map((memberId) => (
                        <li key={memberId} className="flex items-center justify-between gap-2 text-body-sm-regular">
                          <label className="flex min-w-0 items-center gap-2 text-primary">
                            <input
                              type="checkbox"
                              checked={isLocked(memberId) || !(unticked.has(memberId) || isOutOfReach(memberId))}
                              disabled={isLocked(memberId) || isOutOfReach(memberId) || isSubmitting}
                              onChange={() => toggle(memberId)}
                            />
                            <span className="truncate">{nameOf(memberId)}</span>
                          </label>
                          <span
                            className={`shrink-0 text-body-xs-regular ${
                              toRemove.includes(memberId) ? "text-danger-primary" : "text-tertiary"
                            }`}
                          >
                            {statusOf(memberId)}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                  {refusal && (
                    <RateRequiredList
                      refusal={refusal}
                      memberIds={refusal.member_ids.filter((memberId) => toAdd.includes(memberId))}
                      answers={answers}
                      onChange={setAnswers}
                      nameOf={nameOf}
                    />
                  )}
                </>
              )}
            </div>
          </DialogBody>
        </DialogMain>
        <DialogActions>
          <div className="flex w-full items-center justify-end gap-2">
            <Button variant="secondary" size="md" stretch="auto" label="Cancel" onClick={handleClose} />
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              label={applyLabel(toAdd.length, toRemove.length)}
              disabled={toAdd.length + toRemove.length === 0 || isSubmitting}
              loading={isSubmitting}
              onClick={handleApply}
            />
          </div>
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
});
