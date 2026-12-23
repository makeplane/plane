/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { IWorkspaceMember, TProjectMembership } from "@plane/types";
import { renderFormattedDate } from "@plane/utils";
// components
import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
import { MemberHeaderColumn } from "@/components/project/member-header-column";
import { AccountTypeColumn, NameColumn } from "@/components/project/settings/member-columns";
import { TIME_ALLOCATION_FLAG_CODE } from "@/components/project/settings/time-allocation";
import { TimeAllocationColumn } from "@/components/project/settings/time-allocation-column";
import { useProjectManagerAccess } from "@/components/project/use-project-manager-access";
// helpers
import { canRemoveProjectMember } from "@/helpers/capability-rules";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser, useUserPermissions, useUserProfile } from "@/hooks/store/user";
import { useProjectCapabilities } from "@/hooks/use-effective-capabilities";
import type { IMemberFilters } from "@/store/member/utils";

export interface RowData extends Pick<TProjectMembership, "original_role" | "time_allocation_percent"> {
  member: IWorkspaceMember;
}

type TUseProjectColumnsProps = {
  projectId: string;
  workspaceSlug: string;
};

export const useProjectColumns = (props: TUseProjectColumnsProps) => {
  const { projectId, workspaceSlug } = props;
  // states
  const [removeMemberModal, setRemoveMemberModal] = useState<RowData | null>(null);
  // i18n
  const { t } = useTranslation();

  // store hooks
  const { data: currentUser } = useUser();
  const { allowPermissions, getProjectRoleByWorkspaceSlugAndProjectId } = useUserPermissions();
  // Called from an `observer` component, so reading the profile here re-renders the table when
  // the async profile load lands.
  const { calendarSystem } = useUserProfile();
  const {
    project: {
      filters: { getFilters, updateFilters },
    },
  } = useMember();
  // derived values
  const isAdmin = allowPermissions(
    [EUserPermissions.ADMIN],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug.toString(),
    projectId.toString()
  );
  const currentProjectRole =
    getProjectRoleByWorkspaceSlugAndProjectId(workspaceSlug.toString(), projectId.toString()) ?? EUserPermissions.GUEST;

  const { hasCapability } = useProjectCapabilities(workspaceSlug, projectId);
  const { isRoleEnabled } = useProjectManagerAccess(workspaceSlug, projectId);
  const canManageMembers = hasCapability("project.members.manage", isAdmin);
  const displayFilters = getFilters(projectId);
  // the time allocation column is shown only where the plan grants the feature
  const { allowed: timeAllocationAllowed } = useWorkspaceFeatureAccess(workspaceSlug, TIME_ALLOCATION_FLAG_CODE);

  // handlers
  const handleDisplayFilterUpdate = (filters: Partial<IMemberFilters>) => {
    updateFilters(projectId, filters);
  };

  const columns = [
    {
      key: "Full Name",
      content: "Full name",
      thClassName: "text-left",
      thRender: () => (
        <MemberHeaderColumn
          property="full_name"
          displayFilters={displayFilters}
          handleDisplayFilterUpdate={handleDisplayFilterUpdate}
        />
      ),
      tdRender: (rowData: RowData) => (
        <NameColumn
          rowData={rowData}
          workspaceSlug={workspaceSlug}
          canRemove={canRemoveProjectMember(canManageMembers, {
            ownRole: Number(currentProjectRole),
            targetRole: Number(rowData.original_role ?? EUserPermissions.GUEST),
            isManagerRoleEnabled: isRoleEnabled,
          })}
          currentUser={currentUser}
          setRemoveMemberModal={setRemoveMemberModal}
        />
      ),
    },
    {
      key: "Display Name",
      content: "Display name",
      thRender: () => (
        <MemberHeaderColumn
          property="display_name"
          displayFilters={displayFilters}
          handleDisplayFilterUpdate={handleDisplayFilterUpdate}
        />
      ),
      tdRender: (rowData: RowData) => <div className="w-32">{rowData.member.display_name}</div>,
    },
    {
      key: "Email",
      content: "Email",
      thRender: () => (
        <MemberHeaderColumn
          property="email"
          displayFilters={displayFilters}
          handleDisplayFilterUpdate={handleDisplayFilterUpdate}
        />
      ),
      tdRender: (rowData: RowData) => <div className="w-48 text-secondary">{rowData.member.email}</div>,
    },
    {
      key: "Account Type",
      content: "Account type",
      thRender: () => (
        <MemberHeaderColumn
          property="role"
          displayFilters={displayFilters}
          handleDisplayFilterUpdate={handleDisplayFilterUpdate}
        />
      ),
      tdRender: (rowData: RowData) => (
        <AccountTypeColumn
          rowData={rowData}
          currentProjectRole={currentProjectRole}
          projectId={projectId}
          workspaceSlug={workspaceSlug}
        />
      ),
    },
    ...(timeAllocationAllowed === true
      ? [
          {
            key: "Time allocation",
            content: "Time allocation %",
            thRender: () => <span className="text-body-xs-regular text-secondary">{t("time_allocation.column")}</span>,
            tdRender: (rowData: RowData) => (
              <TimeAllocationColumn
                rowData={rowData}
                projectId={projectId}
                workspaceSlug={workspaceSlug}
                isAdmin={isAdmin}
              />
            ),
          },
        ]
      : []),
    {
      key: "Joining Date",
      content: "Joining date",
      thRender: () => (
        <MemberHeaderColumn
          property="joining_date"
          displayFilters={displayFilters}
          handleDisplayFilterUpdate={handleDisplayFilterUpdate}
        />
      ),
      tdRender: (rowData: RowData) => (
        <div>{renderFormattedDate(rowData?.member?.joining_date, undefined, calendarSystem)}</div>
      ),
    },
  ];
  return {
    columns,
    removeMemberModal,
    setRemoveMemberModal,
    displayFilters,
    handleDisplayFilterUpdate,
  };
};
