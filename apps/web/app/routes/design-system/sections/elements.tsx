/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// propel
import { Icon } from "@makeplane/propel/components/icon";
import { Menu, MenuContent, MenuItem } from "@makeplane/propel/components/menu";
import { Swatch } from "@makeplane/propel/elements/swatch";
import {
  SuggestionMenu,
  SuggestionMenuGroup,
  SuggestionMenuItem,
  SuggestionMenuItemIcon,
  SuggestionMenuItemTitle,
} from "@makeplane/propel/elements/suggestion-menu";
import { AddOutline, CalendarOutline, DeleteOutline, SettingsOutline } from "@makeplane/propel/icons";
// plane
import {
  EntityDetailVotes,
  EntityDetailWidgetSection,
  EntityDetailWidgetToolbar,
  EntityDetailWidgetToolbarGroup,
  EntityDetailWidgetToolbarIconButton,
  EntityDetailWidgetToolbarMenuButton,
  EntityDetailWidgetToolbarTextButton,
} from "@plane/blocks/entity-detail";
import { IntakeStateSelect } from "@plane/blocks/property-select";
import { PlaneLogo } from "@plane/blocks/icons";
// local
import { DSComponent, DSGroup, DSVariant } from "../shared";

const SWATCH_COLORS = ["#2563EB", "#16A34A", "#F59E0B", "#DC2626", "#7C3AED", "#64748B"];

export function ElementsGroup() {
  const [votes, setVotes] = useState<{ up: number; down: number; upMine: boolean; downMine: boolean }>({
    up: 12,
    down: 2,
    upMine: false,
    downMine: false,
  });
  const [sectionOpen, setSectionOpen] = useState(true);

  return (
    <DSGroup
      id="elements"
      title="Elements & widgets"
      description="Styled elements that components are composed from (Swatch, SuggestionMenu), and the entity-detail widgets used on work item, page and cycle detail views."
    >
      <DSComponent
        name="Swatch"
        importPath="@makeplane/propel/elements/swatch"
        description="A colour chip. Used to show label, state and project colours."
      >
        <DSVariant label="colours">
          {SWATCH_COLORS.map((color) => (
            <Swatch key={color} fill={color} />
          ))}
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="SuggestionMenu"
        importPath="@makeplane/propel/elements/suggestion-menu"
        description="Plain list of suggested actions with icon, title and trailing hint. Used by the editor's slash menu and suggestions."
      >
        <DSVariant label="group">
          <div className="w-72">
            <SuggestionMenu>
              <SuggestionMenuGroup>
                <SuggestionMenuItem>
                  <SuggestionMenuItemIcon>
                    <Icon icon={AddOutline} />
                  </SuggestionMenuItemIcon>
                  <SuggestionMenuItemTitle>Add work item</SuggestionMenuItemTitle>
                </SuggestionMenuItem>
                <SuggestionMenuItem>
                  <SuggestionMenuItemIcon>
                    <Icon icon={CalendarOutline} />
                  </SuggestionMenuItemIcon>
                  <SuggestionMenuItemTitle>Insert date</SuggestionMenuItemTitle>
                </SuggestionMenuItem>
                <SuggestionMenuItem>
                  <SuggestionMenuItemIcon>
                    <Icon icon={SettingsOutline} />
                  </SuggestionMenuItemIcon>
                  <SuggestionMenuItemTitle>Settings</SuggestionMenuItemTitle>
                </SuggestionMenuItem>
                <SuggestionMenuItem>
                  <SuggestionMenuItemIcon>
                    <Icon icon={DeleteOutline} />
                  </SuggestionMenuItemIcon>
                  <SuggestionMenuItemTitle>Delete</SuggestionMenuItemTitle>
                </SuggestionMenuItem>
              </SuggestionMenuGroup>
            </SuggestionMenu>
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="EntityDetailWidgetSection / EntityDetailWidgetToolbar"
        importPath="@plane/blocks/entity-detail"
        description="A titled, collapsible section on a detail view, with a toolbar of text, icon and menu buttons."
        wide
      >
        <EntityDetailWidgetSection
          title="Attachments"
          count={2}
          isOpen={sectionOpen}
          onToggle={() => setSectionOpen((value) => !value)}
          actions={
            <EntityDetailWidgetToolbar aria-label="Attachment actions">
              <EntityDetailWidgetToolbarGroup>
                <EntityDetailWidgetToolbarTextButton label="Add" icon={<Icon icon={AddOutline} />} />
                <EntityDetailWidgetToolbarIconButton aria-label="Settings" icon={<Icon icon={SettingsOutline} />} />
                <Menu>
                  <EntityDetailWidgetToolbarMenuButton
                    aria-label="More"
                    label="More"
                    icon={<Icon icon={SettingsOutline} />}
                  />
                  <MenuContent side="bottom" align="end">
                    <MenuItem label="Copy link" />
                    <MenuItem label="Archive" />
                  </MenuContent>
                </Menu>
              </EntityDetailWidgetToolbarGroup>
            </EntityDetailWidgetToolbar>
          }
        >
          <p className="text-13 text-secondary">Section body with two attachments.</p>
        </EntityDetailWidgetSection>
      </DSComponent>

      <DSComponent
        name="EntityDetailVotes"
        importPath="@plane/blocks/entity-detail"
        description="Up/down voting control for feedback items, with counts and labels."
      >
        <DSVariant label="votes">
          <EntityDetailVotes
            upVotesCount={votes.up}
            downVotesCount={votes.down}
            isUpVotedByUser={votes.upMine}
            isDownVotedByUser={votes.downMine}
            onUpVote={() =>
              setVotes((previous) => ({
                ...previous,
                upMine: !previous.upMine,
                up: previous.up + (previous.upMine ? -1 : 1),
              }))
            }
            onDownVote={() =>
              setVotes((previous) => ({
                ...previous,
                downMine: !previous.downMine,
                down: previous.down + (previous.downMine ? -1 : 1),
              }))
            }
            onCountClick={() => {}}
            upVoteLabel="Upvote"
            downVoteLabel="Downvote"
            viewUpVotesLabel="View upvotes"
            viewDownVotesLabel="View downvotes"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="IntakeStateSelect"
        importPath="@plane/blocks/property-select"
        description="State picker for intake items (triage). Shares the state fetcher contract with StateSelect."
      >
        <DSVariant label="variant">
          <IntakeStateSelect
            getValues={() => Promise.resolve({ results: [] })}
            value={null}
            onChange={() => {}}
            variant="select-md"
            placeholder="Intake state"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="PlaneLogo (element)"
        importPath="@plane/blocks/icons"
        description="Projia mark used inside the sidebar and workspace headers."
      >
        <DSVariant label="mark">
          <PlaneLogo width={28} height={18} />
        </DSVariant>
      </DSComponent>
    </DSGroup>
  );
}
