/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { isEmpty } from "lodash-es";
import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
import type { IWorkspaceMember } from "@plane/types";
// components
import { DataTable } from "@/components/common/data-table";
import { MembersLayoutLoader } from "@/components/ui/loader/layouts/members-layout-loader";
import { ConfirmWorkspaceMemberRemove } from "@/components/workspace/confirm-workspace-member-remove";
import type { RowData } from "@/components/workspace/settings/member-columns";
import { MemberRateModal } from "@/components/workspace/settings/member-rate/modal";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUser, useUserPermissions, useUserSettings } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// plane web imports
import { useMemberColumns } from "@/components/workspace/settings/useMemberColumns";

type Props = {
  memberDetails: (IWorkspaceMember | null)[];
  showTimeAllocation?: boolean;
  showJobRole?: boolean;
  showAuthentication?: boolean;
};

export const WorkspaceMembersListItem = observer(function WorkspaceMembersListItem(props: Props) {
  const { memberDetails, showTimeAllocation = false, showJobRole = false, showAuthentication = true } = props;
  const {
    columns,
    workspaceSlug,
    removeMemberModal,
    setRemoveMemberModal,
    hourlyRates,
    mutateHourlyRates,
    rateModalMember,
    setRateModalMember,
  } = useMemberColumns({ showTimeAllocation, showJobRole, showAuthentication });
  // router
  const router = useAppRouter();
  // store hooks
  const { data: currentUser } = useUser();
  const {
    workspace: { removeMemberFromWorkspace },
  } = useMember();
  const { leaveWorkspace } = useUserPermissions();
  const { getWorkspaceRedirectionUrl } = useWorkspace();
  const { fetchCurrentUserSettings } = useUserSettings();
  const { t } = useTranslation();
  // derived values

  const handleLeaveWorkspace = async () => {
    if (!workspaceSlug || !currentUser) return;

    try {
      await leaveWorkspace(workspaceSlug.toString());
      await fetchCurrentUserSettings();
      router.push(getWorkspaceRedirectionUrl());
    } catch (err: unknown) {
      const error = err as { error?: string };
      setToast({
        type: "error",
        title: "Error!",
        message: error?.error || t("something_went_wrong_please_try_again"),
      });
    }
  };

  const handleRemoveMember = async (memberId: string) => {
    if (!workspaceSlug || !memberId) return;

    try {
      await removeMemberFromWorkspace(workspaceSlug.toString(), memberId);
    } catch (err: unknown) {
      const error = err as { error?: string };
      setToast({
        type: "error",
        title: "Error!",
        message: error?.error || t("something_went_wrong_please_try_again"),
      });
    }
  };

  const handleRemove = async (memberId: string) => {
    if (memberId === currentUser?.id) await handleLeaveWorkspace();
    else await handleRemoveMember(memberId);
  };

  // is the member current logged in user
  // const isCurrentUser = memberDetails?.member.id === currentUser?.id;
  // is the current logged in user admin
  // role change access-
  // 1. user cannot change their own role
  // 2. only admin or member can change role
  // 3. user cannot change role of higher role

  if (isEmpty(columns)) return <MembersLayoutLoader />;

  return (
    // propel: a bounded flex column so the Table frame shrinks to the settings page's height and
    // scrolls in its own viewport (the sticky header sticks to that viewport).
    <div className="flex min-h-0 grow flex-col [&_tr[data-suspended]]:opacity-60">
      {removeMemberModal && (
        <ConfirmWorkspaceMemberRemove
          isOpen={removeMemberModal.member.id.length > 0}
          onClose={() => setRemoveMemberModal(null)}
          userDetails={{
            id: removeMemberModal.member.id,
            display_name: removeMemberModal.member.display_name || "",
          }}
          onSubmit={() => handleRemove(removeMemberModal.member.id)}
        />
      )}
      {rateModalMember && hourlyRates && workspaceSlug && (
        <MemberRateModal
          workspaceSlug={workspaceSlug.toString()}
          memberId={rateModalMember.member.id}
          memberName={rateModalMember.member.display_name || rateModalMember.member.email || ""}
          rates={hourlyRates.rates.filter((rate) => rate.member_id === rateModalMember.member.id)}
          canEdit={hourlyRates.can_edit}
          isMultiCurrency={hourlyRates.multi_currency}
          onClose={() => setRateModalMember(null)}
          onChanged={() => mutateHourlyRates()}
        />
      )}
      <DataTable<RowData>
        columns={columns ?? []}
        data={
          (memberDetails?.filter((member): member is IWorkspaceMember => member !== null) ?? []) as unknown as RowData[]
        }
        keyExtractor={(rowData) => rowData?.member.id ?? ""}
        getRowProps={(rowData) => ({ "data-suspended": rowData.is_active === false ? "" : undefined })}
      />
    </div>
  );
});
