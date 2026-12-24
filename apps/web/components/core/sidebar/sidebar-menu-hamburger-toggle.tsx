/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { RightSidePaneOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { useAppTheme } from "@/hooks/store/use-app-theme";

export const SidebarHamburgerToggle = observer(function SidebarHamburgerToggle() {
  // store hooks
  const { sidebarCollapsed, toggleSidebar } = useAppTheme();
  const { t } = useTranslation();

  const handleClick = (e: React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    toggleSidebar();
  };

  return (
    <button
      type="button"
      aria-label={t(sidebarCollapsed ? "aria_labels.projects_sidebar.expand_sidebar" : "aria_labels.projects_sidebar.collapse_sidebar")}
      className="group grid size-7 flex-shrink-0 place-items-center rounded-sm bg-surface-2 transition-colors hover:bg-layer-1"
      onClick={handleClick}
    >
      <RightSidePaneOutline className="size-3.5 text-secondary transition-colors group-hover:text-primary" />
    </button>
  );
});
