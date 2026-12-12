/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import type { ComponentProps } from "react";
// propel
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import * as PropelIcons from "@makeplane/propel/icons";
import {
  Menu,
  MenuCheckboxItem,
  MenuContent,
  MenuFooter,
  MenuGroup,
  MenuItem,
  MenuLabel,
  MenuLinkItem,
  MenuRadioGroup,
  MenuRadioItem,
  MenuSearch,
  MenuSeparator,
  MenuSubmenu,
  MenuSubmenuContent,
  MenuSubmenuTrigger,
  MenuTrigger,
} from "@makeplane/propel/components/menu";
import { Shortcut } from "@makeplane/propel/components/shortcut";
// local
import type { TDesignSystemTemplateId } from "@/helpers/design-system-templates";
import { DSComponent, DSGroup, DSVariant } from "../shared";
import { STREAMLINE_COLOR_MAP } from "../streamline-color-map";

/** A trigger button for the menu examples. */
function MenuButtonTrigger({ label, template }: { label: string; template: TDesignSystemTemplateId }) {
  return (
    <MenuTrigger
      render={
        <Button
          stretch="auto"
          label={label}
          variant="secondary"
          size="md"
          icon={renderMenuIcon("MoreHorizontalOutline", template)}
        />
      }
    />
  );
}

type MenuIconName = keyof typeof PropelIcons;

/**
 * Modern uses the Streamline Color icon where one is mapped, and the Propel glyph in the Modern accent
 * colour otherwise. Other templates keep the Propel glyph.
 */
function renderMenuIcon(name: MenuIconName, template: TDesignSystemTemplateId) {
  const streamlineFile = template === "modern" ? STREAMLINE_COLOR_MAP[name] : undefined;
  if (streamlineFile) {
    return (
      <img src={`/design-system/streamline-color/${streamlineFile}.svg`} width={16} height={16} alt="" aria-hidden />
    );
  }
  const glyph = PropelIcons[name] as ComponentProps<typeof Icon>["icon"];
  const icon = <Icon icon={glyph} />;
  return template === "modern" ? <span className="flex text-accent-primary">{icon}</span> : icon;
}

type TMenusGroupProps = { template: TDesignSystemTemplateId };

export function MenusGroup({ template }: TMenusGroupProps) {
  const menuIcon = (name: MenuIconName) => renderMenuIcon(name, template);

  const [checked, setChecked] = useState({ archived: false, starred: true });
  const [sortOrder, setSortOrder] = useState("updated");
  const [density, setDensity] = useState("comfortable");
  const [searchQuery, setSearchQuery] = useState("");

  const normalizedQuery = searchQuery.trim().toLowerCase();
  const projects = ["Website redesign", "Mobile app", "Q3 roadmap", "Infrastructure"].filter((project) =>
    project.toLowerCase().includes(normalizedQuery)
  );

  return (
    <DSGroup
      id="menus"
      title="Menus"
      description={
        template === "modern"
          ? "Modern: menu icons use the Streamline Color icon where one exists (CC BY 4.0, Streamline), and the Modern accent glyph otherwise. The rest of the menu anatomy is unchanged."
          : "Every part of a menu: the trigger, the popup, labels, groups, separators, items in each variant and state, checkbox and radio rows, submenus, search, links and the footer. The examples below open for real."
      }
    >
      <DSComponent
        name="Menu (structure)"
        importPath="@makeplane/propel/components/menu"
        description="The anatomy of a menu: Menu wraps a MenuTrigger and a MenuContent. The popup holds labels, groups, items and separators, and an optional MenuFooter pinned at the bottom."
        wide
      >
        <DSVariant label="anatomy (click the trigger)">
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_minmax(0,22rem)]">
            <div className="flex min-h-[18rem] items-start justify-start rounded-lg border border-dashed border-subtle p-4">
              <Menu modal={false}>
                <MenuTrigger
                  render={
                    <Button
                      stretch="auto"
                      label="Work item actions"
                      variant="secondary"
                      size="md"
                      icon={renderMenuIcon("MoreHorizontalOutline", template)}
                    />
                  }
                />
                <MenuContent side="bottom" align="start">
                  <MenuGroup>
                    <MenuLabel meta="PLA-42">Work item</MenuLabel>
                    <MenuItem label="Edit" icon={menuIcon("EditOutline")} trailing={<Shortcut keys="E" />} />
                    <MenuItem label="Duplicate" icon={menuIcon("CopyOutline")} />
                    <MenuItem label="Share" icon={menuIcon("ShareOutline")} />
                  </MenuGroup>
                  <MenuSeparator />
                  <MenuGroup>
                    <MenuLabel>Move</MenuLabel>
                    <MenuItem label="Export" icon={menuIcon("ExportOutline")} />
                    <MenuItem label="Archive" icon={menuIcon("ArchiveOutline")} />
                  </MenuGroup>
                  <MenuSeparator />
                  <MenuItem label="Delete" variant="danger" icon={menuIcon("DeleteOutline")} />
                  <MenuFooter>
                    <span className="text-caption-md-regular text-tertiary">Last edited 2 hours ago</span>
                  </MenuFooter>
                </MenuContent>
              </Menu>
            </div>
            <ol className="flex flex-col gap-3 text-13 text-secondary">
              <li>
                <span className="font-medium text-primary">1. Menu</span>: the root. Holds open state, not visuals.
              </li>
              <li>
                <span className="font-medium text-primary">2. MenuTrigger</span>: the element that opens the menu.
                Usually a Button, IconButton or SplitButton.
              </li>
              <li>
                <span className="font-medium text-primary">3. MenuContent</span>: the popup. Set side and align to place
                it.
              </li>
              <li>
                <span className="font-medium text-primary">4. MenuLabel</span>: a section title, with optional meta on
                the right.
              </li>
              <li>
                <span className="font-medium text-primary">5. MenuGroup</span> and{" "}
                <span className="font-medium text-primary">MenuSeparator</span>: group related rows and divide groups.
              </li>
              <li>
                <span className="font-medium text-primary">6. MenuItem and other rows</span>: the actions, checkboxes,
                radios, submenus and links.
              </li>
              <li>
                <span className="font-medium text-primary">7. MenuFooter</span>: non-interactive chrome at the bottom.
              </li>
            </ol>
          </div>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="MenuItem"
        importPath="@makeplane/propel/components/menu"
        description="A single action row. Variant sets the emphasis (neutral, accent for the primary action, danger for destructive). A description under the title makes the row taller."
      >
        <DSVariant label="variant">
          <Menu modal={false}>
            <MenuButtonTrigger template={template} label="Variants" />
            <MenuContent side="bottom" align="start">
              <MenuItem label="Neutral action" icon={menuIcon("EditOutline")} />
              <MenuItem label="Accent action" variant="accent" icon={menuIcon("StarOutline")} />
              <MenuItem label="Danger action" variant="danger" icon={menuIcon("DeleteOutline")} />
            </MenuContent>
          </Menu>
        </DSVariant>
        <DSVariant label="with description">
          <Menu modal={false}>
            <MenuButtonTrigger template={template} label="Stacked" />
            <MenuContent side="bottom" align="start">
              <MenuItem
                label="Share view"
                description="Anyone with the link can see this view."
                icon={menuIcon("ShareOutline")}
              />
              <MenuItem
                label="Archive project"
                description="Hidden from lists. You can restore it later."
                icon={menuIcon("ArchiveOutline")}
              />
            </MenuContent>
          </Menu>
        </DSVariant>
        <DSVariant label="trailing, secondary text, selected, disabled">
          <Menu modal={false}>
            <MenuButtonTrigger template={template} label="Details" />
            <MenuContent side="bottom" align="start">
              <MenuItem label="Open" trailing={<Shortcut keys="Enter" />} />
              <MenuItem label="Assigned to me" secondaryText="12" icon={menuIcon("UserOutline")} selected />
              <MenuItem label="Restore" disabled icon={menuIcon("ArchiveOutline")} />
            </MenuContent>
          </Menu>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="MenuLabel / MenuGroup / MenuSeparator"
        importPath="@makeplane/propel/components/menu"
        description="Structure inside the popup. MenuLabel titles a section (meta sits on the right), MenuGroup keeps related rows together, and MenuSeparator draws the divider between groups."
      >
        <DSVariant label="grouped popup">
          <Menu modal={false}>
            <MenuButtonTrigger template={template} label="Groups" />
            <MenuContent side="bottom" align="start">
              <MenuGroup>
                <MenuLabel>Views</MenuLabel>
                <MenuItem label="All work items" icon={menuIcon("FolderOutline")} />
                <MenuItem label="My work" icon={menuIcon("UserOutline")} />
              </MenuGroup>
              <MenuSeparator />
              <MenuGroup>
                <MenuLabel meta="3">Saved filters</MenuLabel>
                <MenuItem label="Due this week" icon={menuIcon("CalendarOutline")} />
                <MenuItem label="High priority" icon={menuIcon("FilterOutline")} />
              </MenuGroup>
            </MenuContent>
          </Menu>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="MenuCheckboxItem"
        importPath="@makeplane/propel/components/menu"
        description="A row that toggles a boolean. Used for multi-select filters and view options. The check sits on the right, so the label stays aligned."
      >
        <DSVariant label="toggle options (live)">
          <Menu modal={false}>
            <MenuButtonTrigger template={template} label="View options" />
            <MenuContent side="bottom" align="start">
              <MenuCheckboxItem
                label="Show archived"
                checked={checked.archived}
                onCheckedChange={(next) => setChecked((prev) => ({ ...prev, archived: next }))}
              />
              <MenuCheckboxItem
                label="Show starred only"
                checked={checked.starred}
                onCheckedChange={(next) => setChecked((prev) => ({ ...prev, starred: next }))}
              />
            </MenuContent>
          </Menu>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="MenuRadioGroup / MenuRadioItem"
        importPath="@makeplane/propel/components/menu"
        description="A group where exactly one row is selected. Use it for a single choice, such as sort order or density."
      >
        <DSVariant label="single choice (live)">
          <Menu modal={false}>
            <MenuButtonTrigger template={template} label="Sort and density" />
            <MenuContent side="bottom" align="start">
              <MenuGroup>
                <MenuLabel>Sort by</MenuLabel>
                <MenuRadioGroup value={sortOrder} onValueChange={(value) => setSortOrder(String(value))}>
                  <MenuRadioItem value="updated" label="Last updated" />
                  <MenuRadioItem value="created" label="Created" />
                  <MenuRadioItem value="priority" label="Priority" />
                </MenuRadioGroup>
              </MenuGroup>
              <MenuSeparator />
              <MenuGroup>
                <MenuLabel>Density</MenuLabel>
                <MenuRadioGroup value={density} onValueChange={(value) => setDensity(String(value))}>
                  <MenuRadioItem value="comfortable" label="Comfortable" />
                  <MenuRadioItem value="compact" label="Compact" />
                </MenuRadioGroup>
              </MenuGroup>
            </MenuContent>
          </Menu>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="MenuSubmenu / MenuSubmenuTrigger / MenuSubmenuContent"
        importPath="@makeplane/propel/components/menu"
        description="A row that opens a second popup beside the first. Use it to group a long set of options, such as filters by property. The submenu can carry its own search."
      >
        <DSVariant label="submenu with search (live)">
          <Menu modal={false}>
            <MenuButtonTrigger template={template} label="Projects" />
            <MenuContent side="bottom" align="start">
              <MenuSubmenu>
                <MenuSubmenuTrigger label="Move to project" icon={menuIcon("FolderOutline")} />
                <MenuSubmenuContent
                  search={
                    <MenuSearch
                      aria-label="Search projects"
                      placeholder="Search projects"
                      value={searchQuery}
                      onValueChange={setSearchQuery}
                      autoComplete="off"
                    />
                  }
                >
                  {projects.length > 0 ? (
                    projects.map((project) => <MenuItem key={project} label={project} />)
                  ) : (
                    <p className="px-2 py-1.5 text-caption-md-regular text-placeholder">No matches found</p>
                  )}
                </MenuSubmenuContent>
              </MenuSubmenu>
              <MenuItem label="Create project" icon={menuIcon("FolderOutline")} />
            </MenuContent>
          </Menu>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="MenuSearch"
        importPath="@makeplane/propel/components/menu"
        description="A search field at the top of a popup. Typing filters the list below it; it resets when the menu closes."
      >
        <DSVariant label="filter the list (live)">
          <Menu modal={false}>
            <MenuButtonTrigger template={template} label="Search menu" />
            <MenuContent side="bottom" align="start">
              <MenuSearch
                aria-label="Search projects"
                placeholder="Search projects"
                value={searchQuery}
                onValueChange={setSearchQuery}
                autoComplete="off"
                resetOnClose
              />
              <MenuSeparator />
              {projects.length > 0 ? (
                projects.map((project) => <MenuItem key={project} label={project} icon={menuIcon("SearchOutline")} />)
              ) : (
                <p className="px-2 py-1.5 text-caption-md-regular text-placeholder">No matches found</p>
              )}
            </MenuContent>
          </Menu>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="MenuLinkItem"
        importPath="@makeplane/propel/components/menu"
        description="A row that navigates. It looks like a MenuItem, and external links get a trailing indicator."
      >
        <DSVariant label="internal and external">
          <Menu modal={false}>
            <MenuButtonTrigger template={template} label="Links" />
            <MenuContent side="bottom" align="start">
              <MenuLinkItem label="Open settings" href="#settings" icon={menuIcon("SettingsOutline")} />
              <MenuLinkItem
                label="Documentation"
                href="https://docs.plane.so"
                external
                icon={menuIcon("LinkOutline")}
              />
            </MenuContent>
          </Menu>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="MenuFooter"
        importPath="@makeplane/propel/components/menu"
        description="Non-interactive footer pinned below the list. Use it for a hint or a status line, not for actions."
      >
        <DSVariant label="footer">
          <Menu modal={false}>
            <MenuButtonTrigger template={template} label="Footer" />
            <MenuContent side="bottom" align="start">
              <MenuItem label="Rename" icon={menuIcon("EditOutline")} />
              <MenuFooter>
                <span className="text-caption-md-regular text-tertiary">Press Esc to close</span>
              </MenuFooter>
            </MenuContent>
          </Menu>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="MenuContent placement"
        importPath="@makeplane/propel/components/menu"
        description="The popup can open on any side of its trigger, aligned to the start, center or end. Pick the side that keeps the popup on screen."
      >
        <DSVariant label="side × align (live)">
          <div className="grid grid-cols-2 gap-3">
            {(["bottom", "top"] as const).flatMap((side) =>
              (["start", "end"] as const).map((align) => (
                <Menu key={`${side}-${align}`} modal={false}>
                  <MenuButtonTrigger template={template} label={`${side} · ${align}`} />
                  <MenuContent side={side} align={align}>
                    <MenuItem label="First action" />
                    <MenuItem label="Second action" />
                  </MenuContent>
                </Menu>
              ))
            )}
          </div>
        </DSVariant>
      </DSComponent>
    </DSGroup>
  );
}
