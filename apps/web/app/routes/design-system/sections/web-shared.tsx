/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// propel
import { Icon } from "@makeplane/propel/components/icon";
import { Button } from "@makeplane/propel/components/button";
import { FolderOutline, LockOutline, SettingsOutline } from "@makeplane/propel/icons";
// plane
import { THEME_OPTIONS } from "@plane/constants";
import type { I_THEME_OPTION } from "@plane/constants";
import type { TPage } from "@plane/types";
// web shared components
import { CountChip } from "@/components/common/count-chip";
import { EmptyState } from "@/components/common/empty-state";
import { LogoSpinner } from "@/components/common/logo-spinner";
import { PageAccessIcon } from "@/components/common/page-access-icon";
import { ProIcon } from "@/components/common/pro-icon";
import { RemovableChip } from "@/components/common/removable-chip";
import { SwitcherLabel } from "@/components/common/switcher-label";
import { LayoutErrorBoundary } from "@/components/common/layout-error-boundary";
import { LockedComponent } from "@/components/icons/locked-component";
import { getFileIcon } from "@/components/icons/attachment/attachment-icon";
import { ThemeSwitch } from "@/components/core/theme/theme-switch";
import { InputColorPicker } from "@/components/core/theme/input-color-picker";
import { SingleProgressStats } from "@/components/core/sidebar/single-progress-stats";
import { ProjectsLoader } from "@/components/ui/loader/projects-loader";
import { ViewListLoader } from "@/components/ui/loader/view-list-loader";
import { NotificationsLoader } from "@/components/ui/loader/notification-loader";
import { PagesLoader } from "@/components/ui/loader/pages-loader";
import emptyIssue from "@/app/assets/empty-state/issue.svg?url";
// local
import { DSComponent, DSGroup, DSVariant } from "../shared";

const FILE_TYPES = ["pdf", "png", "doc", "csv", "zip", "js", "figma", "mp3"];

export function WebSharedGroup() {
  const [themeOption, setThemeOption] = useState<I_THEME_OPTION | null>(THEME_OPTIONS[0] ?? null);
  const [hex, setHex] = useState("#3B82F6");
  const [chips, setChips] = useState(["Bug", "Urgent"]);

  return (
    <DSGroup
      id="web-shared"
      title="App shared components"
      description="Reusable components from apps/web/components that are not tied to one feature: empty states, chips, badges, loaders, file icons, theme controls and sidebar stats."
    >
      <DSComponent
        name="EmptyState"
        importPath="apps/web/components/common/empty-state"
        description="Standard empty state with an illustration, a title, copy and an optional primary action."
      >
        <DSVariant label="with action">
          <div className="w-full">
            <EmptyState
              title="No issues yet"
              description="Create an issue to start tracking work."
              image={emptyIssue}
              primaryButton={{ text: "Create issue", onClick: () => {} }}
            />
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="RemovableChip"
        importPath="apps/web/components/common/removable-chip"
        description="Filter or applied-value chip with a remove control. soft and outline variants."
      >
        <DSVariant label="variant">
          {chips.map((chip) => (
            <RemovableChip
              key={chip}
              label={chip}
              ariaLabel={`Remove ${chip}`}
              variant="soft"
              icon={<Icon icon={FolderOutline} />}
              onRemove={() => setChips((previous) => previous.filter((value) => value !== chip))}
            />
          ))}
          <RemovableChip label="Outline" ariaLabel="Remove outline" variant="outline" onRemove={() => {}} />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="CountChip"
        importPath="apps/web/components/common/count-chip"
        description="Compact numeric chip for counts in tabs and headers."
      >
        <DSVariant label="values">
          <CountChip count={4} />
          <CountChip count="99+" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="ProIcon"
        importPath="apps/web/components/common/pro-icon"
        description="Marks a feature as available on a paid plan."
      >
        <DSVariant label="on tint">
          <span className="rounded-md bg-accent-primary p-1.5">
            <ProIcon className="h-3.5 w-3.5 text-on-color" />
          </span>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="PageAccessIcon"
        importPath="apps/web/components/common/page-access-icon"
        description="Shows whether a page is public or private."
      >
        <DSVariant label="access">
          <PageAccessIcon {...({ access: 0 } as TPage)} />
          <PageAccessIcon {...({ access: 1 } as TPage)} />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="SwitcherLabel"
        importPath="apps/web/components/common/switcher-label"
        description="Icon plus name label used by workspace and project switchers."
      >
        <DSVariant label="label">
          <SwitcherLabel LabelIcon={SettingsOutline} name="Workspace settings" type="lucide" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="LogoSpinner (common)"
        importPath="apps/web/components/common/logo-spinner"
        description="App-level wrapper around the Projia mark spinner for full-page loading."
      >
        <DSVariant label="loading">
          <LogoSpinner />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="LockedComponent"
        importPath="apps/web/components/icons/locked-component"
        description="Lock badge shown over a control the current plan does not include."
      >
        <DSVariant label="locked">
          <LockedComponent toolTipContent="Available on the Pro plan" />
          <Button
            stretch="auto"
            label="Locked action"
            variant="secondary"
            size="md"
            icon={<Icon icon={LockOutline} />}
            disabled
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="getFileIcon"
        importPath="apps/web/components/icons/attachment/attachment-icon"
        description="Maps a file extension to its icon. Falls back to a generic document glyph."
      >
        <DSVariant label="file types">
          {FILE_TYPES.map((fileType) => (
            <span key={fileType} className="flex flex-col items-center gap-1 text-10 text-tertiary">
              {getFileIcon(fileType, 28)}
              {fileType}
            </span>
          ))}
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Skeleton loaders"
        importPath="apps/web/components/ui/loader/*"
        description="Page-specific skeletons for projects, pages, notifications and view lists. They keep the final layout while data loads."
        wide
      >
        <DSVariant label="projects">
          <div className="w-full">
            <ProjectsLoader />
          </div>
        </DSVariant>
        <DSVariant label="view list">
          <div className="w-full">
            <ViewListLoader />
          </div>
        </DSVariant>
        <DSVariant label="notifications">
          <div className="w-full">
            <NotificationsLoader />
          </div>
        </DSVariant>
        <DSVariant label="pages">
          <div className="w-full">
            <PagesLoader />
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="ThemeSwitch"
        importPath="apps/web/components/core/theme/theme-switch"
        description="Theme picker (light, dark, contrast, custom) used in profile appearance settings."
      >
        <DSVariant label="select">
          <ThemeSwitch value={themeOption} onChange={setThemeOption} />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="InputColorPicker"
        importPath="apps/web/components/core/theme/input-color-picker"
        description="Hex input with a colour swatch, used by theme customisation."
      >
        <DSVariant label="input">
          <InputColorPicker name="ds-color" value={hex} onChange={setHex} hasError={false} placeholder="#000000" />
          <InputColorPicker name="ds-color-error" value="#zz" onChange={() => {}} hasError placeholder="#000000" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="SingleProgressStats"
        importPath="apps/web/components/core/sidebar/single-progress-stats"
        description="Sidebar stat row: a title, the completed count of the total, and a selectable state."
      >
        <DSVariant label="states">
          <div className="w-full">
            <SingleProgressStats title="Completed" completed={12} total={20} />
          </div>
          <div className="w-full">
            <SingleProgressStats title="Selected" completed={4} total={8} selected onClick={() => {}} />
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="LayoutErrorBoundary"
        importPath="apps/web/components/common/layout-error-boundary"
        description="Error boundary for page layouts. Shows a retry affordance when a child throws, and renders its children otherwise."
      >
        <DSVariant label="healthy child">
          <LayoutErrorBoundary>
            <span className="text-13 text-secondary">Children render normally inside the boundary.</span>
          </LayoutErrorBoundary>
        </DSVariant>
      </DSComponent>
    </DSGroup>
  );
}
