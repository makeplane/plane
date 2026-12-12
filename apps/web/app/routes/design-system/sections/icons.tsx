/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ComponentType } from "react";
// propel
import { Icon } from "@makeplane/propel/components/icon";
import * as PropelIcons from "@makeplane/propel/icons";
// plane
import {
  AccentureLogo,
  BlockedIcon,
  BlockerIcon,
  DolbyLogo,
  ModuleStatusIcon,
  PlaneLockup,
  PlaneLogo,
  PriorityIcon,
  SonyLogo,
  StateGroupIcon,
  ZerodhaLogo,
} from "@plane/blocks/icons";
// local
import { DSComponent, DSGroup, DSVariant } from "../shared";
import type { TDesignSystemTemplateId } from "@/helpers/design-system-templates";
import { STREAMLINE_COLOR_MAP } from "../streamline-color-map";

type GlyphComponent = ComponentType<{ height?: number; width?: number; className?: string; "aria-hidden"?: boolean }>;

const PROPEL_ICON_ENTRIES: [string, GlyphComponent][] = (Object.entries(PropelIcons) as [string, unknown][]).filter(
  (entry): entry is [string, GlyphComponent] => typeof entry[1] === "function"
);

type TIconsGroupProps = { template: TDesignSystemTemplateId };

export function IconsGroup({ template }: TIconsGroupProps) {
  const isModern = template === "modern";
  return (
    <DSGroup
      id="icons"
      title="Icons & brand marks"
      description={
        isModern
          ? "Modern: Projia icons with a Streamline Color match use that colour icon (CC BY 4.0, Streamline). The rest use the Modern duotone. Brand marks keep their colours."
          : "Propel's full icon set (filled and outline), Projia's state, priority and module icons, and the brand marks."
      }
    >
      <DSComponent
        name="Icon"
        importPath="@makeplane/propel/components/icon"
        description="Wraps an icon source with size and tint. Use it inside buttons and menus so the glyph follows the design tokens."
      >
        <DSVariant label="tints">
          <Icon icon={PropelIcons.SearchOutline} tint="secondary" />
          <Icon icon={PropelIcons.SearchOutline} tint="tertiary" />
          <Icon icon={PropelIcons.SearchOutline} tint="placeholder" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Icon set"
        importPath="@makeplane/propel/icons"
        description={`All ${PROPEL_ICON_ENTRIES.length} icons exported by Propel. Each tile shows the export name.`}
        wide
      >
        <div className="grid grid-cols-[repeat(auto-fill,minmax(7.5rem,1fr))] gap-2">
          {PROPEL_ICON_ENTRIES.map(([name, Glyph]) => {
            const streamlineFile = isModern ? STREAMLINE_COLOR_MAP[name] : undefined;
            return (
              <div
                key={name}
                className="ds-icon-tile flex flex-col items-center gap-1.5 rounded-md border border-subtle bg-surface-1 p-2"
                title={streamlineFile ? `${name} (Streamline Color: ${streamlineFile})` : name}
              >
                {streamlineFile ? (
                  <img
                    src={`/design-system/streamline-color/${streamlineFile}.svg`}
                    width={28}
                    height={28}
                    alt=""
                    aria-hidden
                  />
                ) : (
                  <Glyph height={20} width={20} className="text-primary" aria-hidden />
                )}
                <span className="line-clamp-2 text-center text-[10px] leading-tight break-all text-tertiary">
                  {name}
                </span>
              </div>
            );
          })}
        </div>
      </DSComponent>

      <DSComponent
        name="PriorityIcon"
        importPath="@plane/blocks/icons"
        description="Priority glyph (urgent, high, medium, low, none), used in property selects and work item rows."
      >
        <DSVariant label="priority">
          {(["urgent", "high", "medium", "low", "none"] as const).map((priority) => (
            <span key={priority} className="flex items-center gap-1.5 text-12 text-secondary">
              <PriorityIcon priority={priority} />
              {priority}
            </span>
          ))}
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="StateGroupIcon"
        importPath="@plane/blocks/icons"
        description="Workflow state glyph for backlog, unstarted, started, completed and cancelled groups."
      >
        <DSVariant label="state groups">
          {(["backlog", "unstarted", "started", "completed", "cancelled"] as const).map((stateGroup) => (
            <span key={stateGroup} className="flex items-center gap-1.5 text-12 text-secondary">
              <StateGroupIcon stateGroup={stateGroup} color="#60646C" percentage={50} size="sm" />
              {stateGroup}
            </span>
          ))}
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="ModuleStatusIcon"
        importPath="@plane/blocks/icons"
        description="Status glyph for modules: backlog, planned, in progress, paused, completed and cancelled."
      >
        <DSVariant label="module status">
          {(["backlog", "planned", "in-progress", "paused", "completed", "cancelled"] as const).map((status) => (
            <span key={status} className="flex items-center gap-1.5 text-12 text-secondary">
              <ModuleStatusIcon status={status} />
              {status}
            </span>
          ))}
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="BlockedIcon / BlockerIcon"
        importPath="@plane/blocks/icons"
        description="Dependency markers shown on work items that are blocked or block others."
      >
        <DSVariant label="dependency">
          <BlockedIcon />
          <BlockerIcon />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="PlaneLogo / PlaneLockup"
        importPath="@plane/blocks/icons"
        description="The Projia mark and the full wordmark lockup. Both accept width, height and colour."
      >
        <DSVariant label="logo">
          <PlaneLogo width={48} height={30} />
          <PlaneLockup width={220} height={46} />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Brand marks"
        importPath="@plane/blocks/icons"
        description="Customer and partner marks used on onboarding and marketing surfaces."
      >
        <DSVariant label="marks">
          <AccentureLogo />
          <DolbyLogo />
          <SonyLogo />
          <ZerodhaLogo />
        </DSVariant>
      </DSComponent>
    </DSGroup>
  );
}
