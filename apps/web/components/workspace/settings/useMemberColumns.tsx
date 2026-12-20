/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { useParams } from "next/navigation";
import { EUserPermissions, EUserPermissionsLevel, LOGIN_MEDIUM_LABELS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { renderFormattedDate } from "@plane/utils";
import { MemberHeaderColumn } from "@/components/project/member-header-column";
import type { RowData } from "@/components/workspace/settings/member-columns";
import { AccountTypeColumn, NameColumn } from "@/components/workspace/settings/member-columns";
import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
import { MemberTimeAllocationCell } from "@/components/teams/member-time-allocation-cell";
import { useMemberTimeAllocation } from "@/components/teams/use-member-time-allocation";
import { useWorkspaceRoles } from "@/components/teams/use-workspace-roles";
import { TIME_ALLOCATION_FLAG_CODE } from "@/components/project/settings/time-allocation";
import { MemberRateCell } from "@/components/workspace/settings/member-rate/cell";
import { useMemberHourlyRates } from "@/components/workspace/settings/member-rate/helper";
import { useMember } from "@/hooks/store/use-member";
import { useUser, useUserPermissions, useUserProfile } from "@/hooks/store/user";
import type { IMemberFilters } from "@/store/member/utils";

export const useMemberColumns = (
  options: { showTimeAllocation?: boolean; showJobRole?: boolean; showAuthentication?: boolean } = {}
) => {
  // states
  const [removeMemberModal, setRemoveMemberModal] = useState<RowData | null>(null);
  const [rateModalMember, setRateModalMember] = useState<RowData | null>(null);

  const { workspaceSlug } = useParams();

  const { data: currentUser } = useUser();
  const { allowPermissions } = useUserPermissions();
  // Called from an `observer` component, so reading the profile here re-renders the table when
  // the async profile load lands.
  const { calendarSystem } = useUserProfile();
  const {
    workspace: {
      filtersStore: { filters, updateFilters },
    },
  } = useMember();
  const { t } = useTranslation();
  const { data: hourlyRates, mutate: mutateHourlyRates } = useMemberHourlyRates(workspaceSlug?.toString());
  // the planned time per member is shown only on the Teams hub, and only where the plan grants it
  const { allowed: timeAllocationAllowed } = useWorkspaceFeatureAccess(
    workspaceSlug?.toString(),
    TIME_ALLOCATION_FLAG_CODE
  );
  const isTimeAllocationShown = options.showTimeAllocation === true && timeAllocationAllowed === true;
  // the job role is shown on the Teams hub only, next to the access column
  const isJobRoleShown = options.showJobRole === true;
  // the authentication method is listed in workspace settings, not on the Teams hub
  const isAuthenticationShown = options.showAuthentication !== false;
  const { roles: workspaceRoles } = useWorkspaceRoles(workspaceSlug?.toString());
  const { byMember: timeAllocationByMember } = useMemberTimeAllocation(
    isTimeAllocationShown ? workspaceSlug?.toString() : null
  );

  // derived values
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);

  // oxlint-disable-next-line unicorn/consistent-function-scoping
  const isSuspended = (rowData: RowData) => rowData.is_active === false;

  // handlers
  const handleDisplayFilterUpdate = (filterUpdates: Partial<IMemberFilters>) => {
    updateFilters(filterUpdates);
  };

  const columns = [
    {
      key: "Full name",
      content: t("workspace_settings.settings.members.details.full_name"),
      thClassName: "text-left",
      thRender: () => (
        <MemberHeaderColumn
          property="full_name"
          displayFilters={filters}
          handleDisplayFilterUpdate={handleDisplayFilterUpdate}
        />
      ),
      tdRender: (rowData: RowData) => (
        <NameColumn
          rowData={rowData}
          workspaceSlug={workspaceSlug}
          isAdmin={isAdmin}
          currentUser={currentUser}
          setRemoveMemberModal={setRemoveMemberModal}
        />
      ),
    },

    {
      key: "Display name",
      content: t("workspace_settings.settings.members.details.display_name"),
      tdRender: (rowData: RowData) => <div className="max-w-32 truncate">{rowData.member.display_name}</div>,
      thRender: () => (
        <MemberHeaderColumn
          property="display_name"
          displayFilters={filters}
          handleDisplayFilterUpdate={handleDisplayFilterUpdate}
        />
      ),
    },

    {
      key: "Email address",
      content: t("workspace_settings.settings.members.details.email_address"),
      tdRender: (rowData: RowData) => (
        <div className="max-w-32 truncate" title={rowData.member.email}>
          {rowData.member.email}
        </div>
      ),
      thRender: () => (
        <MemberHeaderColumn
          property="email"
          displayFilters={filters}
          handleDisplayFilterUpdate={handleDisplayFilterUpdate}
        />
      ),
    },

    {
      key: "Account type",
      content: t("workspace_settings.settings.members.details.account_type"),
      thRender: () => (
        <MemberHeaderColumn
          property="role"
          titleKey="workspace_settings.settings.members.details.account_type"
          displayFilters={filters}
          handleDisplayFilterUpdate={handleDisplayFilterUpdate}
        />
      ),
      tdRender: (rowData: RowData) => <AccountTypeColumn rowData={rowData} workspaceSlug={workspaceSlug} />,
    },

    {
      key: "Authentication",
      content: t("workspace_settings.settings.members.details.authentication"),
      tdRender: (rowData: RowData) => {
        if (isSuspended(rowData)) return null;
        const loginMedium = rowData.member.last_login_medium;
        if (!loginMedium) return null;
        return <div>{LOGIN_MEDIUM_LABELS[loginMedium]}</div>;
      },
    },

    {
      key: "Joining date",
      content: t("workspace_settings.settings.members.details.joining_date"),
      tdRender: (rowData: RowData) =>
        isSuspended(rowData) ? null : (
          <div dir="rtl">{renderFormattedDate(rowData?.member?.joining_date, undefined, calendarSystem)}</div>
        ),
      thRender: () => (
        <MemberHeaderColumn
          property="joining_date"
          displayFilters={filters}
          handleDisplayFilterUpdate={handleDisplayFilterUpdate}
        />
      ),
    },
  ];

  if (isJobRoleShown) {
    const accessIndex = columns.findIndex((column) => column.key === "Account type");
    columns.splice(accessIndex + 1, 0, {
      key: "Job role",
      content: t("team_hub.job_role"),
      tdRender: (rowData: RowData) => {
        const role = workspaceRoles.find((item) => item.id === rowData.member.workspace_role);
        return <div className="max-w-32 truncate">{role ? role.title : t("team_hub.no_role")}</div>;
      },
    });
  }

  if (isTimeAllocationShown)
    columns.splice(columns.length - 1, 0, {
      key: "Time allocation",
      content: t("time_allocation.column"),
      tdRender: (rowData: RowData) => (
        <MemberTimeAllocationCell allocation={timeAllocationByMember.get(rowData.member.id)} />
      ),
    });

  if (hourlyRates)
    columns.splice(4, 0, {
      key: "Hourly rate",
      content: t("workspace_settings.settings.members.hourly_rate.title"),
      tdRender: (rowData: RowData) => (
        <MemberRateCell
          data={hourlyRates}
          memberId={rowData.member.id}
          isSuspended={isSuspended(rowData)}
          onOpen={() => setRateModalMember(rowData)}
        />
      ),
    });

  if (!isAuthenticationShown) {
    const authenticationIndex = columns.findIndex((column) => column.key === "Authentication");
    if (authenticationIndex !== -1) columns.splice(authenticationIndex, 1);
  }

  return {
    columns,
    workspaceSlug,
    removeMemberModal,
    setRemoveMemberModal,
    hourlyRates,
    mutateHourlyRates,
    rateModalMember,
    setRateModalMember,
  };
};
