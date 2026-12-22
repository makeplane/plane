/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import type { TTeamMemberInput, TWorkspaceRole } from "@/services/team.service";

type Props = {
  memberIds: string[];
  assignments: TTeamMemberInput[];
  roles: TWorkspaceRole[];
  displayName: (memberId: string) => string;
  onToggle: (memberId: string) => void;
  onRoleChange: (memberId: string, roleId: string | null) => void;
};

/** The workspace members, each with a checkbox to add them and, once added, a select of the workspace roles. */
export function TeamMemberPicker({ memberIds, assignments, roles, displayName, onToggle, onRoleChange }: Props) {
  const { t } = useTranslation();
  return (
    <div className="flex max-h-56 flex-col gap-1 overflow-y-auto">
      {memberIds.map((memberId) => {
        const assignment = assignments.find((member) => member.member_id === memberId);
        return (
          <div key={memberId} className="flex items-center gap-2">
            <label className="flex min-w-0 flex-1 items-center gap-2 text-body-sm-regular text-primary">
              <input type="checkbox" checked={!!assignment} onChange={() => onToggle(memberId)} />
              <span className="truncate">{displayName(memberId)}</span>
            </label>
            {assignment && (
              <select
                aria-label={t("team_hub.role_of", { name: displayName(memberId) })}
                value={assignment.role_id ?? ""}
                onChange={(event) => onRoleChange(memberId, event.target.value || null)}
                className="rounded-md border border-subtle bg-layer-1 px-2 py-1 text-body-xs-regular text-primary"
              >
                <option value="">{t("team_hub.no_role")}</option>
                {roles.map((role) => (
                  <option key={role.id} value={role.id}>
                    {role.title}
                  </option>
                ))}
              </select>
            )}
          </div>
        );
      })}
    </div>
  );
}
