/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// hoc/withDockItems.tsx
import React from "react";
import { observer } from "mobx-react";
import { useParams, usePathname } from "next/navigation";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { ChatOutline, HomeOutline, Projects, TeamspacesOutline, WorkspaceOutline } from "@makeplane/propel/icons";
import { COMPANY_DASHBOARD_FLAG_CODE } from "@/components/company-dashboard/access";
import { useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
import type { AppSidebarItemData } from "@/components/sidebar/sidebar-item";
import { useTeamDashboardAccess } from "@/components/team-dashboard/access";
import { useChat } from "@/hooks/store/use-chat";
import { useUserPermissions } from "@/hooks/store/user";
import { usePlatformTemplate } from "@/hooks/use-platform-template";
import { useWorkspaceFeatureFlag } from "@/hooks/use-workspace-feature-flag";
import { useWorkspacePaths } from "@/hooks/use-workspace-paths";

type WithDockItemsProps = {
  dockItems: (AppSidebarItemData & { shouldRender: boolean })[];
};

export function withDockItems<P extends WithDockItemsProps>(WrappedComponent: React.ComponentType<P>) {
  const ComponentWithDockItems = observer(function ComponentWithDockItems(props: Omit<P, keyof WithDockItemsProps>) {
    const { workspaceSlug } = useParams();
    const { t } = useTranslation();
    const { isProjectsPath, isNotificationsPath, isProjectsHubPath, isWorkSpacesHubPath, isTeamsHubPath } =
      useWorkspacePaths();
    const template = usePlatformTemplate();
    const { allowPermissions } = useUserPermissions();
    const slug = workspaceSlug?.toString();
    const { allowed: isCompanyDashboardAllowed } = useWorkspaceFeatureAccess(slug, COMPANY_DASHBOARD_FLAG_CODE);

    const teamsHref = useTeamDashboardAccess(slug) ? "/" + slug + "/teams/dashboard/" : "/" + slug + "/teams/roles/";

    // Work Spaces opens the company dashboard for admins whose plan includes it; everyone else gets the Views list.
    const isDashboardAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, slug);
    const workSpacesHref =
      isDashboardAdmin && isCompanyDashboardAllowed === true
        ? "/" + slug + "/dashboard/"
        : "/" + slug + "/workspace-views/";

    const chat = useChat();
    const isChatAllowed = useWorkspaceFeatureFlag(slug)("chat");
    const isChatPath = usePathname().startsWith(`/${slug}/chat`);
    const chatItem = {
      label: t("chat.menu"),
      icon: <ChatOutline className="size-5" />,
      href: `/${workspaceSlug}/chat/`,
      isActive: isChatPath,
      badge: chat.totalUnread,
      shouldRender: isChatAllowed,
    };

    const isInHubs = isProjectsPath && !isNotificationsPath && !isChatPath;

    // The Modern template splits the rail into hubs (Home, Work Spaces, Projects); each hub shows its own sidebar.
    // Every other template keeps the single Projects item.
    const dockItems: (AppSidebarItemData & { shouldRender: boolean })[] =
      template === "modern"
        ? [
            {
              label: t("sidebar.home"),
              icon: <HomeOutline className="size-5" />,
              href: `/${workspaceSlug}/`,
              isActive: isInHubs && !isProjectsHubPath && !isWorkSpacesHubPath && !isTeamsHubPath,
              shouldRender: true,
            },
            {
              label: t("sidebar.work_spaces"),
              icon: <WorkspaceOutline className="size-5" />,
              href: workSpacesHref,
              isActive: isInHubs && isWorkSpacesHubPath,
              shouldRender: true,
            },
            {
              label: t("sidebar.teams"),
              icon: <TeamspacesOutline className="size-5" />,
              href: teamsHref,
              isActive: isInHubs && isTeamsHubPath,
              shouldRender: true,
            },
            {
              label: t("sidebar.projects"),
              icon: <Projects className="size-5" />,
              href: `/${workspaceSlug}/projects/`,
              isActive: isInHubs && isProjectsHubPath,
              shouldRender: true,
            },
            chatItem,
          ]
        : [
            {
              label: t("sidebar.projects"),
              icon: <Projects className="size-5" />,
              href: `/${workspaceSlug}/`,
              isActive: isInHubs,
              shouldRender: true,
            },
            chatItem,
          ];

    return <WrappedComponent {...(props as P)} dockItems={dockItems} />;
  });

  return ComponentWithDockItems;
}
