/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React, { useMemo } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { Collapsible } from "@makeplane/propel/components/collapsible";
import { ListItem, ListItemLabel } from "@makeplane/propel/components/list";
import { ListItemLink } from "@makeplane/propel/elements/list";
import { SettingsOutline, UserPlusOutline } from "@makeplane/propel/icons";
// plane imports
import {
  EUserPermissions,
  EUserPermissionsLevel,
  WORKSPACE_SIDEBAR_DYNAMIC_NAVIGATION_ITEMS_LINKS,
  WORKSPACE_SIDEBAR_STATIC_NAVIGATION_ITEMS,
  WORKSPACE_SIDEBAR_STATIC_NAVIGATION_ITEMS_LINKS,
  WORKSPACE_SIDEBAR_STATIC_PINNED_NAVIGATION_ITEMS_LINKS,
} from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import { COMPANY_DASHBOARD_FLAG_CODE } from "@/components/company-dashboard/access";
import { hasYourWorkMenuItem, useHomeTabsAccess, useWorkspaceFeatureAccess } from "@/components/home/home-tabs-access";
import { ANALYTICS_FLAG_CODE, isAnalyticsEntryShown } from "@/components/analytics/analytics-access";
import { ANALYTIC_FLAG_CODE } from "@/components/analytics/overview/task-report/use-analytic-access";
// hooks
import { useChat } from "@/hooks/store/use-chat";
import { useUserPermissions } from "@/hooks/store/user";
import useLocalStorage from "@/hooks/use-local-storage";
import {
  usePersonalNavigationPreferences,
  useWorkspaceNavigationPreferences,
} from "@/hooks/use-navigation-preferences";
import { SidebarItemBase } from "./sidebar-item";
import { ChatUnreadBadge } from "@/components/chat/unread-badge";
import { useCanInviteToWorkspace } from "@/hooks/use-can-invite-to-workspace";

type TSidebarMenuItemsProps = {
  // Static links (Home, Inbox, Your work, ...). The Modern Home hub shows these without the Workspace group.
  showStatic?: boolean;
  // The collapsible Workspace group (Projects, Views, Analytics, Archives). The Modern Work Spaces hub shows only this.
  showWorkspace?: boolean;
  // Settings and Invite members, shown at the end of the Workspace group in the Modern Work Spaces hub.
  showActions?: boolean;
};

/**
 * Settings and Invite members. They used to sit on the active workspace row of the workspace switcher.
 */
const WorkspaceActionItems = observer(function WorkspaceActionItems() {
  // translation
  const { t } = useTranslation();
  // router
  const { workspaceSlug } = useParams();
  const pathname = usePathname();
  // store hooks
  const { allowPermissions } = useUserPermissions();
  // derived values
  const slug = workspaceSlug?.toString() || "";
  const canInvite = useCanInviteToWorkspace(slug || undefined);
  const isMembersPath = pathname.startsWith(`/${slug}/settings/members`);
  const isSettingsPath = pathname.startsWith(`/${slug}/settings`) && !isMembersPath;
  const actions = [
    {
      key: "settings",
      label: t("settings"),
      href: `/${slug}/settings/`,
      icon: <SettingsOutline className="size-4 flex-shrink-0" />,
      canShow: allowPermissions(
        [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
        EUserPermissionsLevel.WORKSPACE,
        slug
      ),
      isActive: isSettingsPath,
    },
    {
      key: "invite_members",
      label: t("project_settings.members.invite_members.title"),
      href: `/${slug}/settings/members/`,
      icon: <UserPlusOutline className="size-4 flex-shrink-0" />,
      canShow: canInvite,
      isActive: isMembersPath,
    },
  ];

  return (
    <>
      {actions
        .filter((action) => action.canShow)
        .map((action) => (
          <ListItem key={action.key} density="comfortable">
            <ListItemLink
              href={action.href}
              render={<Link href={action.href} />}
              aria-current={action.isActive ? "page" : undefined}
            >
              {action.icon}
              <ListItemLabel>{action.label}</ListItemLabel>
            </ListItemLink>
          </ListItem>
        ))}
    </>
  );
});

export const SidebarMenuItems = observer(function SidebarMenuItems(props: TSidebarMenuItemsProps) {
  const { showStatic = true, showWorkspace = true, showActions = false } = props;
  // routers
  const { setValue: toggleWorkspaceMenu, storedValue: isWorkspaceMenuOpen } = useLocalStorage<boolean>(
    "is_workspace_menu_open",
    true
  );

  // hooks
  const { preferences: personalPreferences } = usePersonalNavigationPreferences();
  const { preferences: workspacePreferences } = useWorkspaceNavigationPreferences();
  // translation
  const { t } = useTranslation();
  // router
  const { workspaceSlug } = useParams();
  const { allowed: isHomeTabsAllowed } = useHomeTabsAccess(workspaceSlug?.toString());
  const { allowed: isCompanyDashboardAllowed } = useWorkspaceFeatureAccess(
    workspaceSlug?.toString(),
    COMPANY_DASHBOARD_FLAG_CODE
  );

  const { allowed: isChartsAllowed } = useWorkspaceFeatureAccess(workspaceSlug?.toString(), ANALYTICS_FLAG_CODE);
  const { allowed: isTaskReportAllowed } = useWorkspaceFeatureAccess(workspaceSlug?.toString(), ANALYTIC_FLAG_CODE);
  const showAnalytics = isAnalyticsEntryShown(isChartsAllowed, isTaskReportAllowed);

  const chat = useChat();
  const { allowed: isChatAllowed } = useWorkspaceFeatureAccess(workspaceSlug?.toString(), "chat");
  const workspaceChatId = chat.workspaceConversation?.id;
  const renderChatBadge = (key: string) => {
    if (key === "chat") return <ChatUnreadBadge count={chat.totalUnread} />;
    if (key === "workspace_chat") return <ChatUnreadBadge count={chat.unreadOf(workspaceChatId)} />;
    return null;
  };

  const toggleListDisclosure = (isOpen: boolean) => {
    toggleWorkspaceMenu(isOpen);
  };

  // Filter static navigation items based on personal preferences
  const filteredStaticNavigationItems = useMemo(() => {
    const items = [...WORKSPACE_SIDEBAR_STATIC_NAVIGATION_ITEMS_LINKS];
    const personalItems: Array<(typeof items)[0] & { sort_order: number }> = [];

    // Add personal items based on preferences with their sort_order
    const stickiesItem = WORKSPACE_SIDEBAR_STATIC_NAVIGATION_ITEMS["stickies"];
    if (personalPreferences.items.stickies?.enabled && stickiesItem) {
      personalItems.push({
        ...stickiesItem,
        sort_order: personalPreferences.items.stickies.sort_order,
      });
    }
    // My work items: the work items assigned to the user, which were a tab of the Home page. It sits
    // where Your work used to be, and comes with the Home tabs.
    if (isHomeTabsAllowed === true && WORKSPACE_SIDEBAR_STATIC_NAVIGATION_ITEMS["my-work-items"]) {
      personalItems.push({
        ...WORKSPACE_SIDEBAR_STATIC_NAVIGATION_ITEMS["my-work-items"],
        sort_order: personalPreferences.items.your_work?.sort_order ?? 0,
      });
    }
    if (
      personalPreferences.items.your_work?.enabled &&
      hasYourWorkMenuItem(isHomeTabsAllowed) &&
      WORKSPACE_SIDEBAR_STATIC_NAVIGATION_ITEMS["your-work"]
    ) {
      personalItems.push({
        ...WORKSPACE_SIDEBAR_STATIC_NAVIGATION_ITEMS["your-work"],
        sort_order: personalPreferences.items.your_work.sort_order,
      });
    }
    if (personalPreferences.items.drafts?.enabled && WORKSPACE_SIDEBAR_STATIC_NAVIGATION_ITEMS["drafts"]) {
      personalItems.push({
        ...WORKSPACE_SIDEBAR_STATIC_NAVIGATION_ITEMS["drafts"],
        sort_order: personalPreferences.items.drafts.sort_order,
      });
    }

    // Sort personal items by sort_order
    personalItems.sort((a, b) => a.sort_order - b.sort_order);

    // Merge static items with sorted personal items
    const merged = [...items, ...personalItems];
    // Settings sits right under Stickies, or closes the list when Stickies is hidden
    const stickiesIndex = merged.findIndex((item) => item.key === "stickies");
    merged.splice(
      stickiesIndex === -1 ? merged.length : stickiesIndex + 1,
      0,
      WORKSPACE_SIDEBAR_STATIC_NAVIGATION_ITEMS["settings"]
    );
    return merged;
  }, [personalPreferences, isHomeTabsAllowed]);

  // the dashboard link waits for the workspace's flags
  const pinnedWorkspaceItems = WORKSPACE_SIDEBAR_STATIC_PINNED_NAVIGATION_ITEMS_LINKS.filter(
    (item) =>
      (item.key !== "company-dashboard" || isCompanyDashboardAllowed === true) &&
      (item.key !== "workspace_chat" || (isChatAllowed === true && !!workspaceChatId))
    // a copy, the constant is shared
    // oxlint-disable-next-line oxc/no-map-spread
  ).map((item) => (item.key === "workspace_chat" ? { ...item, href: `/chat/${workspaceChatId}` } : item));

  const sortedNavigationItems = useMemo(
    () =>
      WORKSPACE_SIDEBAR_DYNAMIC_NAVIGATION_ITEMS_LINKS.filter((item) => item.key !== "analytics" || showAnalytics)
        // oxlint-disable-next-line oxc/no-map-spread
        .map((item) => {
          const preference = workspacePreferences.items[item.key];
          return {
            ...item,
            sort_order: preference ? preference.sort_order : 0,
          };
        })
        .sort((a, b) => a.sort_order - b.sort_order),
    [workspacePreferences, showAnalytics]
  );

  return (
    <>
      {showStatic && (
        <div className="flex w-full flex-col gap-px">
          {filteredStaticNavigationItems
            .filter((item) => item.key !== "chat" || isChatAllowed === true)
            .map((item, _index) => (
              // oxlint-disable-next-line react/no-array-index-key
              <SidebarItemBase key={`static_${_index}`} item={item} additionalRender={renderChatBadge} />
            ))}
        </div>
      )}
      {showWorkspace && (
        <Collapsible
          placement="sidebar"
          open={!!isWorkspaceMenuOpen}
          onOpenChange={toggleListDisclosure}
          trigger={
            <span className="text-body-xs-semibold whitespace-nowrap text-tertiary">{t("common.workspace")}</span>
          }
        >
          <div className="flex w-full flex-col gap-px">
            {pinnedWorkspaceItems.map((item, _index) => (
              // oxlint-disable-next-line react/no-array-index-key
              <SidebarItemBase key={`static_${_index}`} item={item} additionalRender={renderChatBadge} />
            ))}
            {sortedNavigationItems.map((item, _index) => (
              // oxlint-disable-next-line react/no-array-index-key
              <SidebarItemBase key={`dynamic_${_index}`} item={item} />
            ))}
            {showActions && <WorkspaceActionItems />}
          </div>
        </Collapsible>
      )}
    </>
  );
});
