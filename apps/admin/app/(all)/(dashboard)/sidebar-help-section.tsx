/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { WEB_BASE_URL } from "@plane/constants";

// plane internal packages
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Menu, MenuContent, MenuFooter, MenuLinkItem, MenuTrigger } from "@makeplane/propel/components/menu";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { ArrowNarrowLeftOutline, Github, HelpOutline, NewTabOutline } from "@makeplane/propel/icons";
import { SOURCE_CODE_URL } from "@plane/constants";
import { cn } from "@plane/utils";
import { ensureTrailingSlash } from "@/app/compat/next/helper";
// hooks
import { useInstance, useTheme } from "@/hooks/store";
import { useAdminLanguage } from "@/hooks/use-admin-language";
// assets

const helpOptions = [
  {
    labelKey: "shell.source_code" as const,
    href: SOURCE_CODE_URL,
    Icon: Github,
  },
];

export const AdminSidebarHelpSection = observer(function AdminSidebarHelpSection() {
  const { t, dir } = useAdminLanguage();
  const endSide = dir === "rtl" ? "left" : "right";
  // store
  const { instance } = useInstance();
  const { isSidebarCollapsed, toggleSidebar } = useTheme();

  const redirectionLink = encodeURI(WEB_BASE_URL + "/");
  const toggleSidebarLabel = isSidebarCollapsed ? t("shell.expand_sidebar") : t("shell.collapse_sidebar");

  return (
    <div
      className={cn("flex w-full shrink-0 items-center gap-1 border-t border-subtle px-3 py-3", {
        "flex-col": isSidebarCollapsed,
      })}
    >
      {isSidebarCollapsed ? (
        <Tooltip label={t("shell.go_to_app")} side={endSide}>
          <IconButton
            variant="secondary"
            size="md"
            aria-label={t("shell.go_to_app")}
            showTooltip={false}
            nativeButton={false}
            render={<a href={redirectionLink} aria-label={t("shell.go_to_app")} />}
            icon={<Icon icon={NewTabOutline} />}
          />
        </Tooltip>
      ) : (
        <Button
          variant="secondary"
          size="sm"
          stretch="auto"
          nativeButton={false}
          render={<a href={redirectionLink} aria-label={t("shell.go_to_app")} />}
          icon={<Icon icon={NewTabOutline} />}
          label={t("shell.go_to_app")}
        />
      )}
      <div className={cn("flex items-center gap-1", isSidebarCollapsed ? "flex-col" : "ms-auto")}>
        <Menu modal={false}>
          <Tooltip label={t("shell.help")} side={isSidebarCollapsed ? endSide : "top"}>
            <MenuTrigger
              render={
                <IconButton
                  type="button"
                  variant="ghost"
                  size="md"
                  aria-label={t("shell.help")}
                  showTooltip={false}
                  icon={<Icon icon={HelpOutline} />}
                />
              }
            />
          </Tooltip>
          <MenuContent
            side={isSidebarCollapsed ? endSide : "top"}
            align="end"
            footer={
              instance?.current_version ? (
                <MenuFooter>{t("shell.version", { version: instance.current_version })}</MenuFooter>
              ) : undefined
            }
          >
            {helpOptions.map(({ labelKey, Icon: HelpIcon, href }) => (
              <MenuLinkItem
                key={labelKey}
                href={ensureTrailingSlash(href)}
                external
                target="_blank"
                label={t(labelKey)}
                icon={<Icon icon={HelpIcon} tint="secondary" />}
              />
            ))}
          </MenuContent>
        </Menu>
        <Tooltip label={toggleSidebarLabel} side={isSidebarCollapsed ? endSide : "top"}>
          <IconButton
            type="button"
            variant="ghost"
            size="md"
            aria-label={toggleSidebarLabel}
            aria-expanded={!isSidebarCollapsed}
            aria-controls="admin-sidebar"
            showTooltip={false}
            icon={
              <Icon
                icon={
                  <ArrowNarrowLeftOutline
                    className={cn("size-4 duration-300 motion-reduce:transition-none", {
                      "rotate-180": isSidebarCollapsed !== (dir === "rtl"),
                    })}
                  />
                }
              />
            }
            onClick={() => toggleSidebar(!isSidebarCollapsed)}
          />
        </Tooltip>
      </div>
    </div>
  );
});
