/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { WorkspaceAccessPolicySection } from "@/components/workspace/settings/access-policy-section";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
import { useWorkspace } from "@/hooks/store/use-workspace";
// local imports
import type { Route } from "./+types/page";
import { AccessWorkspaceSettingsHeader } from "./header";

const WorkspaceAccessSettingsPage = observer(function WorkspaceAccessSettingsPage({ params }: Route.ComponentProps) {
  // router
  const { workspaceSlug } = params;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { currentWorkspace } = useWorkspace();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();

  // Only workspace admins may change the restriction; the server enforces this as well.
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const isBlocked = !!workspaceUserInfo && !isAdmin;

  // derived values
  const pageTitle = currentWorkspace?.name
    ? `${currentWorkspace.name} - ${t("workspace_settings.settings.access.title")}`
    : undefined;

  if (isBlocked) {
    return <NotAuthorizedView section="settings" className="h-auto" />;
  }

  return (
    <SettingsContentWrapper header={<AccessWorkspaceSettingsHeader />} hugging>
      <PageHead title={pageTitle} />
      <WorkspaceAccessPolicySection workspaceSlug={workspaceSlug} />
    </SettingsContentWrapper>
  );
});

export default WorkspaceAccessSettingsPage;
