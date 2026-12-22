/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { AnalyticsOutline, ShieldOutline, TeamspacesOutline } from "@makeplane/propel/icons";
import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
// components
import { WORKSPACE_SETTINGS_ICONS } from "@/components/settings/workspace/sidebar/item-icon";
import { useTeamDashboardAccess } from "@/components/team-dashboard/access";
// hooks
import { useAppTheme } from "@/hooks/store/use-app-theme";

const MembersIcon = WORKSPACE_SETTINGS_ICONS.members;

/** The Teams hub sub-menus: Dashboard (for those who may see it), Roles, Members and Teams. */
export const TeamsSidebarMenu = observer(function TeamsSidebarMenu() {
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  const { t } = useTranslation();
  const canSeeDashboard = useTeamDashboardAccess(workspaceSlug?.toString());
  const { toggleSidebar } = useAppTheme();

  // on a narrow screen the sidebar lies over the page, so it closes once a sub-menu is picked, as the other hubs do
  const handleLinkClick = () => {
    if (window.innerWidth < 768) toggleSidebar();
  };

  const items = [
    ...(canSeeDashboard
      ? [{ key: "dashboard", label: t("team_dashboard.menu"), icon: <AnalyticsOutline className="size-4" /> }]
      : []),
    { key: "roles", label: t("team_hub.roles"), icon: <ShieldOutline className="size-4" /> },
    { key: "members", label: t("team_hub.members"), icon: <MembersIcon className="size-4" /> },
    { key: "teams", label: t("team_hub.teams"), icon: <TeamspacesOutline className="size-4" /> },
  ];

  return (
    <div className="flex w-full flex-col gap-px">
      {items.map((item) => {
        const href = `/${workspaceSlug}/teams/${item.key}/`;
        const isActive = pathname.includes(`/${workspaceSlug}/teams/${item.key}`);
        return (
          <Link
            key={item.key}
            href={href}
            onClick={handleLinkClick}
            className={`flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-body-sm-medium ${
              isActive ? "bg-layer-1-hover text-primary" : "text-secondary hover:bg-layer-1-hover"
            }`}
          >
            {item.icon}
            <span>{item.label}</span>
          </Link>
        );
      })}
    </div>
  );
});
