/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { useTranslation } from "@plane/i18n";
import { PageHead } from "@/components/core/page-title";
import { WorkspaceMembersSection } from "@/components/workspace/settings/members-section";
// hooks
import { useWorkspaceMembersAccess } from "@/hooks/use-workspace-members-access";

type Props = {
  workspaceSlug: string;
};

/**
 * The workspace members, opened from the Teams hub. Same list and access rules as workspace settings:
 * guests are refused, and only admins can invite.
 */
export const TeamMembersView = observer(function TeamMembersView({ workspaceSlug }: Props) {
  const { isBlocked } = useWorkspaceMembersAccess();
  const { t } = useTranslation();

  if (isBlocked) {
    return <NotAuthorizedView section="settings" className="h-auto" />;
  }

  return (
    <>
      <PageHead title={t("team_hub.members")} />
      <div className="relative h-full w-full min-w-0 overflow-y-auto p-6">
        <WorkspaceMembersSection
          workspaceSlug={workspaceSlug}
          showTimeAllocation
          showJobRole
          showAuthentication={false}
        />
      </div>
    </>
  );
});
