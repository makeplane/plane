/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React, { useMemo } from "react";
import { observer } from "mobx-react";
import { Collapsible } from "@makeplane/propel/components/collapsible";
import { MoreHorizontalOutline } from "@makeplane/propel/icons";
// plane imports
import {
  WORKSPACE_SIDEBAR_DYNAMIC_NAVIGATION_ITEMS_LINKS,
  WORKSPACE_SIDEBAR_STATIC_NAVIGATION_ITEMS_LINKS,
  WORKSPACE_SIDEBAR_STATIC_PINNED_NAVIGATION_ITEMS_LINKS,
} from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import { ListItem, ListItemLabel } from "@makeplane/propel/components/list";
import { ListItemButton } from "@makeplane/propel/elements/list";
// store hooks
import { useAppTheme } from "@/hooks/store/use-app-theme";
import useLocalStorage from "@/hooks/use-local-storage";
import { useWorkspaceNavigationPreferences } from "@/hooks/use-navigation-preferences";
import { SidebarItemBase } from "./sidebar-item";

export const SidebarMenuItems = observer(function SidebarMenuItems() {
  // routers
  const { setValue: toggleWorkspaceMenu, storedValue: isWorkspaceMenuOpen } = useLocalStorage<boolean>(
    "is_workspace_menu_open",
    true
  );

  // store hooks
  const { isExtendedSidebarOpened, toggleExtendedSidebar } = useAppTheme();
  // hooks
  const { preferences: workspacePreferences } = useWorkspaceNavigationPreferences();
  // translation
  const { t } = useTranslation();

  const toggleListDisclosure = (isOpen: boolean) => {
    toggleWorkspaceMenu(isOpen);
  };

  // "Stickies", "Your work", "Drafts" are generic Plane features not used by the
  // Transcript Tasks integration — hidden regardless of personal preferences to
  // keep the sidebar focused.
  const filteredStaticNavigationItems = useMemo(
    () => [...WORKSPACE_SIDEBAR_STATIC_NAVIGATION_ITEMS_LINKS],
    []
  );

  const sortedNavigationItems = useMemo(
    () =>
      // oxlint-disable-next-line oxc/no-map-spread
      WORKSPACE_SIDEBAR_DYNAMIC_NAVIGATION_ITEMS_LINKS.map((item) => {
        const preference = workspacePreferences.items[item.key];
        return {
          ...item,
          sort_order: preference ? preference.sort_order : 0,
        };
      }).sort((a, b) => a.sort_order - b.sort_order),
    [workspacePreferences]
  );

  return (
    <>
      <div className="flex w-full flex-col gap-px">
        {filteredStaticNavigationItems.map((item, _index) => (
          // oxlint-disable-next-line react/no-array-index-key
          <SidebarItemBase key={`static_${_index}`} item={item} />
        ))}
      </div>
      <Collapsible
        placement="sidebar"
        open={!!isWorkspaceMenuOpen}
        onOpenChange={toggleListDisclosure}
        trigger={<span className="text-body-xs-semibold whitespace-nowrap text-tertiary">{t("common.workspace")}</span>}
      >
        <div className="flex w-full flex-col gap-px">
          {WORKSPACE_SIDEBAR_STATIC_PINNED_NAVIGATION_ITEMS_LINKS.map((item, _index) => (
            // oxlint-disable-next-line react/no-array-index-key
            <SidebarItemBase key={`static_${_index}`} item={item} />
          ))}
          {sortedNavigationItems.map((item, _index) => (
            // oxlint-disable-next-line react/no-array-index-key
            <SidebarItemBase key={`dynamic_${_index}`} item={item} />
          ))}
          <ListItem density="comfortable">
            <ListItemButton
              type="button"
              onClick={() => toggleExtendedSidebar()}
              id="extended-sidebar-toggle"
              aria-label={t(
                isExtendedSidebarOpened
                  ? "aria_labels.projects_sidebar.close_extended_sidebar"
                  : "aria_labels.projects_sidebar.open_extended_sidebar"
              )}
            >
              <MoreHorizontalOutline className="size-4 flex-shrink-0" />
              <ListItemLabel>{isExtendedSidebarOpened ? t("sidebar.hide") : t("sidebar.more")}</ListItemLabel>
            </ListItemButton>
          </ListItem>
        </div>
      </Collapsible>
    </>
  );
});
