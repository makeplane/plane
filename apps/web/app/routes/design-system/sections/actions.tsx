/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// propel
import { AnchorButton } from "@makeplane/propel/components/anchor-button";
import { Button } from "@makeplane/propel/components/button";
import { ButtonGroup, ButtonGroupButton } from "@makeplane/propel/components/button-group";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { IconSplitButton } from "@makeplane/propel/components/icon-split-button";
import { Icon } from "@makeplane/propel/components/icon";
import { IconPill, Pill, PillGroup } from "@makeplane/propel/components/pill";
import { Shortcut } from "@makeplane/propel/components/shortcut";
import { Menu, MenuContent, MenuItem } from "@makeplane/propel/components/menu";
import { SplitButton } from "@makeplane/propel/components/split-button";
import { TextButton } from "@makeplane/propel/components/text-button";
import { IconToggle, Toggle } from "@makeplane/propel/components/toggle";
import { Toolbar, ToolbarButton, ToolbarGroup, ToolbarSeparator } from "@makeplane/propel/components/toolbar";
import {
  AddOutline,
  BoldOutline,
  ItalicOutline,
  SearchOutline,
  SettingsOutline,
  DeleteOutline,
  ExportOutline,
} from "@makeplane/propel/icons";
// local
import { DSComponent, DSGroup, DSVariant } from "../shared";

const BUTTON_VARIANTS = ["primary", "secondary", "tertiary", "ghost", "danger", "danger-outline"] as const;
const SIZES = ["xs", "sm", "md", "lg"] as const;

export function ActionsGroup() {
  const [pressed, setPressed] = useState<string>("bold");
  const [view, setView] = useState<"list" | "board">("list");

  return (
    <DSGroup
      id="actions"
      title="Actions"
      description="Everything that triggers something: buttons, icon buttons, split buttons, toggles, pills, toolbars and keyboard shortcuts."
    >
      <DSComponent
        name="Button"
        importPath="@makeplane/propel/components/button"
        description="Primary text action. Accepts a leading or trailing icon, a loading state and a disabled state."
        wide
      >
        {BUTTON_VARIANTS.map((variant) => (
          <DSVariant key={variant} label={`variant: ${variant}`}>
            <Button stretch="auto" label="Label" variant={variant} size="md" />
            <Button stretch="auto" label="With icon" variant={variant} size="md" icon={<Icon icon={AddOutline} />} />
            <Button
              stretch="auto"
              label="Trailing"
              variant={variant}
              size="md"
              icon={<Icon icon={ExportOutline} />}
              iconPosition="end"
            />
          </DSVariant>
        ))}
        <DSVariant label="size">
          {SIZES.map((size) => (
            <Button key={size} label={`size ${size}`} variant="secondary" size={size} stretch="auto" />
          ))}
        </DSVariant>
        <DSVariant label="states">
          <Button stretch="auto" label="Loading" variant="primary" size="md" loading />
          <Button stretch="auto" label="Disabled" variant="primary" size="md" disabled />
          <Button label="Full width" variant="secondary" size="md" stretch="full" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="IconButton"
        importPath="@makeplane/propel/components/icon-button"
        description="Square, icon-only action. Always pass an aria-label; set showTooltip to surface the name on hover."
      >
        <DSVariant label="variant × size">
          {BUTTON_VARIANTS.slice(0, 4).map((variant) => (
            <IconButton
              key={variant}
              aria-label={`${variant} icon button`}
              icon={<Icon icon={SettingsOutline} />}
              variant={variant}
              size="md"
              showTooltip
            />
          ))}
          <IconButton aria-label="Small" icon={<Icon icon={SearchOutline} />} variant="secondary" size="sm" />
          <IconButton aria-label="Extra small" icon={<Icon icon={SearchOutline} />} variant="secondary" size="xs" />
        </DSVariant>
        <DSVariant label="danger">
          <IconButton aria-label="Delete" icon={<Icon icon={DeleteOutline} />} variant="danger" size="md" />
          <IconButton
            aria-label="Delete outline"
            icon={<Icon icon={DeleteOutline} />}
            variant="danger-outline"
            size="md"
          />
          <IconButton aria-label="Loading" icon={<Icon icon={AddOutline} />} variant="primary" size="md" loading />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="AnchorButton"
        importPath="@makeplane/propel/components/anchor-button"
        description="A button that renders as a link. Use for navigation that should look like an action."
      >
        <DSVariant label="variant">
          <AnchorButton label="Anchor primary" href="#actions" variant="primary" size="md" />
          <AnchorButton label="Anchor secondary" href="#actions" variant="secondary" size="md" />
          <AnchorButton label="External" href="https://plane.so" variant="secondary" size="md" external />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="TextButton"
        importPath="@makeplane/propel/components/text-button"
        description="Borderless, text-only action for inline and secondary actions."
      >
        <DSVariant label="variant">
          <TextButton label="Secondary" variant="secondary" size="md" />
          <TextButton label="Ghost" variant="secondary" size="md" />
          <TextButton label="With icon" variant="secondary" size="md" icon={<Icon icon={AddOutline} />} />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="ButtonGroup"
        importPath="@makeplane/propel/components/button-group"
        description="Joined buttons that behave as one segmented control. Mark the active one with aria-pressed."
      >
        <DSVariant label="segmented">
          <ButtonGroup size="md">
            <ButtonGroupButton label="List" aria-pressed={view === "list"} onClick={() => setView("list")} />
            <ButtonGroupButton label="Board" aria-pressed={view === "board"} onClick={() => setView("board")} />
            <ButtonGroupButton label="Gantt" aria-pressed={false} />
          </ButtonGroup>
        </DSVariant>
        <DSVariant label="size sm">
          <ButtonGroup size="sm">
            <ButtonGroupButton label="Day" icon={<Icon icon={AddOutline} />} />
            <ButtonGroupButton label="Week" />
          </ButtonGroup>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="SplitButton"
        importPath="@makeplane/propel/components/split-button"
        description="A primary action with a secondary menu trigger attached to its edge."
      >
        <DSVariant label="variant">
          <Menu>
            <SplitButton label="Create" menuLabel="More create options" variant="primary" size="md" />
            <MenuContent side="bottom" align="start">
              <MenuItem label="Create as draft" />
              <MenuItem label="Create from template" />
            </MenuContent>
          </Menu>
          <Menu>
            <SplitButton label="Export" menuLabel="More export options" variant="secondary" size="md" />
            <MenuContent side="bottom" align="start">
              <MenuItem label="Export as CSV" />
              <MenuItem label="Export as JSON" />
            </MenuContent>
          </Menu>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="IconSplitButton"
        importPath="@makeplane/propel/components/icon-split-button"
        description="Icon-only version of SplitButton, for compact toolbars."
      >
        <DSVariant label="variant">
          <Menu>
            <IconSplitButton
              icon={<Icon icon={AddOutline} />}
              aria-label="Add"
              menuLabel="More add options"
              variant="primary"
              size="md"
            />
            <MenuContent side="bottom" align="start">
              <MenuItem label="Add work item" />
              <MenuItem label="Add module" />
            </MenuContent>
          </Menu>
          <Menu>
            <IconSplitButton
              icon={<Icon icon={ExportOutline} />}
              aria-label="Export"
              menuLabel="More export options"
              variant="secondary"
              size="md"
            />
            <MenuContent side="bottom" align="start">
              <MenuItem label="Export as CSV" />
              <MenuItem label="Export as JSON" />
            </MenuContent>
          </Menu>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="IconToggle"
        importPath="@makeplane/propel/components/toggle"
        description="Icon-only on/off control. Used for formatting and view toggles."
      >
        <DSVariant label="icon toggles">
          <IconToggle value="bold" aria-label="Bold" icon={<Icon icon={BoldOutline} />} variant="ghost" size="md" />
          <IconToggle
            value="italic"
            aria-label="Italic"
            icon={<Icon icon={ItalicOutline} />}
            variant="ghost"
            size="md"
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Toggle"
        importPath="@makeplane/propel/components/toggle"
        description="Labelled pressed/unpressed control. Bind it to a value, the same way a ButtonGroup segment is bound."
      >
        <DSVariant label="pressed state">
          <Toggle
            value="bold"
            label="Bold"
            size="md"
            pressed={pressed === "bold"}
            onPressedChange={() => setPressed("bold")}
          />
          <Toggle
            value="italic"
            label="Italic"
            size="md"
            pressed={pressed === "italic"}
            onPressedChange={() => setPressed("italic")}
          />
          <Toggle value="link" label="Link" size="md" startIcon={<Icon icon={ExportOutline} />} />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Pill / PillGroup / IconPill"
        importPath="@makeplane/propel/components/pill"
        description="Compact rounded chips used for filters, tags and property values. IconPill is the icon-only form."
      >
        <DSVariant label="variant">
          <PillGroup size="md">
            <Pill label="Default" variant="outline" size="md" />
            <Pill label="Ghost" variant="ghost" size="md" />
            <Pill label="Placeholder" variant="outline" size="md" placeholder />
          </PillGroup>
        </DSVariant>
        <DSVariant label="with icons · sizes">
          <Pill label="Start icon" variant="outline" size="sm" startIcon={<Icon icon={AddOutline} />} />
          <Pill label="End icon" variant="outline" size="md" endIcon={<Icon icon={ExportOutline} />} />
          <Pill label="Loading" variant="outline" size="md" loading />
          <IconPill aria-label="Icon pill" icon={<Icon icon={SettingsOutline} />} size="md" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Shortcut"
        importPath="@makeplane/propel/components/shortcut"
        description="Renders keyboard shortcut hints, typically inside menus and tooltips."
      >
        <DSVariant label="sizes">
          <Shortcut keys="⌘K" />
          <Shortcut keys="⌘⇧P" />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Toolbar / ToolbarButton"
        importPath="@makeplane/propel/components/toolbar"
        description="Horizontal action bar with grouped buttons and separators."
        wide
      >
        <Toolbar size="md" elevation="flat">
          <ToolbarGroup>
            <ToolbarButton label="Add" icon={<Icon icon={AddOutline} />} />
            <ToolbarButton label="Export" icon={<Icon icon={ExportOutline} />} />
          </ToolbarGroup>
          <ToolbarSeparator />
          <ToolbarGroup>
            <ToolbarButton label="Search" icon={<Icon icon={SearchOutline} />} />
            <ToolbarButton label="Settings" icon={<Icon icon={SettingsOutline} />} />
          </ToolbarGroup>
        </Toolbar>
      </DSComponent>
    </DSGroup>
  );
}
