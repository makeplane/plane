/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// components
import { observer } from "mobx-react";
import { cn } from "@plane/utils";
import { TopNavPowerK } from "@/components/navigation";
import { UserMenuRoot } from "@/components/workspace/sidebar/user-menu-root";
import { WorkspaceMenuRoot } from "@/components/workspace/sidebar/workspace-menu-root";
import { useAppRailPreferences } from "@/hooks/use-navigation-preferences";
// local imports

export const TopNavigationRoot = observer(function TopNavigationRoot() {
  // store hooks
  const { preferences } = useAppRailPreferences();

  const showLabel = preferences.displayMode === "icon_with_label";

  return (
    <div
      className={cn(
        "desktop-header z-27 flex min-h-10 w-full items-center gap-2 bg-canvas px-3.5 transition-all duration-300 md:gap-0",
        {
          "px-2": !showLabel,
        }
      )}
    >
      <div className="flex shrink-0 items-center gap-1.5 md:flex-1">
        {/* Workspace Menu */}
        <div className="shrink-0">
          <WorkspaceMenuRoot variant="top-navigation" />
        </div>
      </div>
      {/* Power K Search */}
      <div className="desktop-header-actions min-w-0 flex-1 md:flex-none">
        <TopNavPowerK />
      </div>
      {/* Additional Actions */}
      <div className="desktop-header-actions flex shrink-0 items-center justify-end gap-1 md:flex-1">
        {/* Notifications inbox and help menu are generic Plane features not used
            by the Transcript Tasks integration — hidden to keep the top nav focused. */}
        {/* <Tooltip label={t("sidebar.inbox")} side="bottom">
          <IconButton
            variant="ghost"
            size="md"
            aria-label={t("sidebar.inbox")}
            aria-current={pathname?.includes("/notifications/") ? "page" : undefined}
            render={
              <Link
                href={`/${workspaceSlug?.toString()}/notifications/`}
                className={
                  pathname?.includes("/notifications/") ? "bg-layer-transparent-selected !text-icon-primary" : undefined
                }
              />
            }
          >
            <span className="relative flex">
              <InboxOutline className="size-4.5" />
              {totalNotifications > 0 && (
                <span className="absolute top-0 right-0 size-2 rounded-full bg-danger-primary" />
              )}
            </span>
          </IconButton>
        </Tooltip>
        <HelpMenuRoot /> */}
        <UserMenuRoot />
      </div>
    </div>
  );
});
