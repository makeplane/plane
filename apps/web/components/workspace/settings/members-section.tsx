/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import { Button } from "@makeplane/propel/components/button";
import { ExpandableSearch } from "@makeplane/propel/components/expandable-search";
import { setToast } from "@plane/blocks/toast";
import type { IWorkspaceBulkInviteFormData } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { CountChip } from "@/components/common/count-chip";
import { SettingsHeading } from "@/components/settings/heading";
import { formatPersianNumber } from "@/components/workspace/billing/constants";
import { SendWorkspaceInvitationModal } from "@/components/workspace/members";
import { WorkspaceMembersList } from "@/components/workspace/settings/members-list";
import { MemberListFiltersDropdown } from "@/components/project/dropdowns/filters/member-list";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useCanInviteToWorkspace } from "@/hooks/use-can-invite-to-workspace";
import { useWorkspaceMembersAccess } from "@/hooks/use-workspace-members-access";

type Props = {
  workspaceSlug: string;
  /** Shows the planned time per member across projects (the Teams hub). */
  showTimeAllocation?: boolean;
  /** Shows the job role of each member (the Teams hub). */
  showJobRole?: boolean;
  /** Shows how each member signs in (workspace settings). The Teams hub hides it. */
  showAuthentication?: boolean;
};

/** The workspace members list with search, role filter and invitations. Used by the settings page and the Teams hub. */
export const WorkspaceMembersSection = observer(function WorkspaceMembersSection({
  workspaceSlug,
  showTimeAllocation = false,
  showJobRole = false,
  showAuthentication = true,
}: Props) {
  // states
  const [inviteModal, setInviteModal] = useState(false);
  const [searchQuery, setSearchQuery] = useState<string>("");
  // store hooks
  const {
    workspace: { workspaceMemberIds, inviteMembersToWorkspace, filtersStore },
  } = useMember();
  const { t } = useTranslation();
  const { canPerformWorkspaceMemberActions, canPerformWorkspaceAdminActions } = useWorkspaceMembersAccess();
  const canInvite = useCanInviteToWorkspace(workspaceSlug);

  const handleWorkspaceInvite = async (data: IWorkspaceBulkInviteFormData) => {
    try {
      await inviteMembersToWorkspace(workspaceSlug, data);

      setInviteModal(false);

      setToast({
        type: "success",
        title: "Success!",
        message: t("workspace_settings.settings.members.invitations_sent_successfully"),
      });
    } catch (error: unknown) {
      // The invitation service rethrows the parsed response body, so a 403 arrives as a plain
      // object and never passes `instanceof Error`. Reading the fields directly is what makes the
      // Persian server message reach the user instead of the generic fallback.
      const err = error as {
        code?: string;
        error?: string;
        message?: string;
        seat_limit?: number | null;
        seats_used?: number;
      };
      const isSeatLimitReached = err?.code === "seat_limit_reached";
      const message = err?.error ?? err?.message;
      setToast({
        type: "error",
        title: isSeatLimitReached ? "سقف صندلی تکمیل است" : "خطا در ارسال دعوت‌نامه",
        message: isSeatLimitReached
          ? `${message ?? "سقف صندلی این ورک‌اسپیس تکمیل است و دعوت‌نامه‌ای ارسال نشد."}${
              err.seat_limit === null || err.seat_limit === undefined
                ? ""
                : ` (${formatPersianNumber(err.seats_used ?? 0)} از ${formatPersianNumber(err.seat_limit)} صندلی)`
            }`
          : `${message ?? t("something_went_wrong_please_try_again")}`,
      });

      throw error;
    }
  };

  // Handler for role filter updates
  const handleRoleFilterUpdate = (role: string) => {
    const currentFilters = filtersStore.filters;
    const currentRoles = currentFilters?.roles || [];
    const updatedRoles = currentRoles.includes(role) ? currentRoles.filter((r) => r !== role) : [...currentRoles, role];

    filtersStore.updateFilters({
      roles: updatedRoles.length > 0 ? updatedRoles : undefined,
    });
  };

  const appliedRoleFilters = filtersStore.filters?.roles || [];

  return (
    <>
      <SendWorkspaceInvitationModal
        isOpen={inviteModal}
        onClose={() => setInviteModal(false)}
        onSubmit={handleWorkspaceInvite}
      />
      <section
        className={cn("size-full", {
          "opacity-60": !canPerformWorkspaceMemberActions,
        })}
      >
        <SettingsHeading
          className="pb-4"
          title={
            <span className="flex items-center gap-2.5">
              {t("workspace_settings.settings.members.title")}
              {workspaceMemberIds && workspaceMemberIds.length > 0 && (
                <CountChip count={workspaceMemberIds.length} className="m-auto h-5" />
              )}
            </span>
          }
          description={t("workspace_settings.settings.members.description")}
          control={
            <div className="flex flex-wrap items-center gap-3">
              <ExpandableSearch
                size="md"
                aria-label={t("common.search.label")}
                clearLabel={t("common.clear")}
                placeholder={`${t("search")}...`}
                value={searchQuery}
                onValueChange={(value) => setSearchQuery(value)}
              />
              <MemberListFiltersDropdown
                appliedFilters={appliedRoleFilters}
                handleUpdate={handleRoleFilterUpdate}
                memberType="workspace"
              />
              {canInvite && (
                <Button
                  variant="primary"
                  size="md"
                  stretch="auto"
                  label={t("workspace_settings.settings.members.add_member")}
                  onClick={() => setInviteModal(true)}
                />
              )}
            </div>
          }
        />
        <WorkspaceMembersList
          searchQuery={searchQuery}
          isAdmin={canPerformWorkspaceAdminActions}
          showTimeAllocation={showTimeAllocation}
          showJobRole={showJobRole}
          showAuthentication={showAuthentication}
        />
      </section>
    </>
  );
});
