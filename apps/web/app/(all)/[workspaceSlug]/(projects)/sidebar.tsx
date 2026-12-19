/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { isEmpty } from "lodash-es";
import { observer } from "mobx-react";
// plane helpers
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import { SidebarWrapper } from "@/components/sidebar/sidebar-wrapper";
import { SidebarFavoritesMenu } from "@/components/workspace/sidebar/favorites/favorites-menu";
import { SidebarProjectsList } from "@/components/workspace/sidebar/projects-list";
import { SidebarQuickActions } from "@/components/workspace/sidebar/quick-actions";
import { SidebarMenuItems } from "@/components/workspace/sidebar/sidebar-menu-items";
import { TeamsSidebarMenu } from "@/components/teams/teams-sidebar-menu";
// hooks
import { useFavorite } from "@/hooks/store/use-favorite";
import { useUserPermissions } from "@/hooks/store/user";
import { usePlatformTemplate } from "@/hooks/use-platform-template";
import { useWorkspacePaths } from "@/hooks/use-workspace-paths";

export const AppSidebar = observer(function AppSidebar() {
  // store hooks
  const { t } = useTranslation();
  const { allowPermissions } = useUserPermissions();
  const { groupedFavorites } = useFavorite();
  const template = usePlatformTemplate();
  const { isProjectsHubPath, isWorkSpacesHubPath, isTeamsHubPath } = useWorkspacePaths();

  // derived values
  const canPerformWorkspaceMemberActions = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.WORKSPACE
  );

  const isFavoriteEmpty = isEmpty(groupedFavorites);
  // With the Modern rail, Home, Work Spaces and Projects are separate hubs and the sidebar shows the active one.
  // Every other template shows all lists together, as before.
  const isHubbed = template === "modern";
  const isWorkSpacesHub = isHubbed && isWorkSpacesHubPath;
  const isTeamsHub = isHubbed && isTeamsHubPath;
  const isHomeHub = isHubbed && !isProjectsHubPath && !isWorkSpacesHubPath && !isTeamsHubPath;
  const showHome = !isHubbed || isHomeHub;
  const showProjects = !isHubbed || isProjectsHubPath;
  const title = isWorkSpacesHub
    ? t("sidebar.work_spaces")
    : isTeamsHub
      ? t("sidebar.teams")
      : isHomeHub
        ? t("sidebar.home")
        : t("sidebar.projects");

  return (
    <SidebarWrapper title={title} showCustomizeNavigation={!isTeamsHub} quickActions={<SidebarQuickActions />}>
      {/* Home hub: static links. Every other template also shows the Workspace group here. */}
      {showHome && <SidebarMenuItems showWorkspace={!isHubbed} />}
      {/* Work Spaces hub: the Workspace group (Projects, Views, Analytics, Archives) */}
      {isWorkSpacesHub && <SidebarMenuItems showStatic={false} showActions />}
      {/* Teams hub: the Roles and Teams sub-menus */}
      {isTeamsHub && <TeamsSidebarMenu />}
      {/* Favorites Menu */}
      {showProjects && canPerformWorkspaceMemberActions && !isFavoriteEmpty && <SidebarFavoritesMenu />}
      {/* Projects List */}
      {showProjects && <SidebarProjectsList />}
    </SidebarWrapper>
  );
});
