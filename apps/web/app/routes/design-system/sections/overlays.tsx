/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useRef, useState } from "react";
// propel
import {
  AlertDialog,
  AlertDialogActions,
  AlertDialogClose,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogHeader,
  AlertDialogIcon,
  AlertDialogTitle,
} from "@makeplane/propel/components/alert-dialog";
import { Button } from "@makeplane/propel/components/button";
import {
  ContextMenu,
  ContextMenuCheckboxItem,
  ContextMenuContent,
  ContextMenuItem,
  ContextMenuSeparator,
  ContextMenuTrigger,
} from "@makeplane/propel/components/context-menu";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogHeading,
} from "@makeplane/propel/components/dialog";
import {
  Drawer,
  DrawerBody,
  DrawerClose,
  DrawerDescription,
  DrawerFooter,
  DrawerHeader,
  DrawerPanel,
} from "@makeplane/propel/components/drawer";
import { Icon } from "@makeplane/propel/components/icon";
import { Menu, MenuContent, MenuItem, MenuLabel, MenuSeparator, MenuTrigger } from "@makeplane/propel/components/menu";
import {
  Popover,
  PopoverBody,
  PopoverContent,
  PopoverDescription,
  PopoverTitle,
  PopoverTrigger,
} from "@makeplane/propel/components/popover";
import {
  PreviewCard,
  PreviewCardBody,
  PreviewCardContent,
  PreviewCardDescription,
  PreviewCardTitle,
  PreviewCardTrigger,
} from "@makeplane/propel/components/preview-card";
import { CopyOutline, DeleteOutline, EditOutline, ExportOutline, MoreHorizontalOutline } from "@makeplane/propel/icons";
// plane
import { ContextMenu as PlaneContextMenu } from "@plane/blocks/context-menu";
import { ConfirmDialog, TypeToConfirmDialog } from "@plane/blocks/dialog";
import { PortalWrapper } from "@plane/blocks/portal";
// local
import { DSComponent, DSGroup, DSVariant } from "../shared";

export function OverlaysGroup() {
  const [dialogOpen, setDialogOpen] = useState(false);
  const [alertOpen, setAlertOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [typeConfirmOpen, setTypeConfirmOpen] = useState(false);
  const [pinned, setPinned] = useState(true);
  const menuTargetRef = useRef<HTMLDivElement>(null);

  return (
    <DSGroup
      id="overlays"
      title="Overlays & menus"
      description="Dialogs, drawers, popovers, preview cards and menus. The live examples below open for real."
    >
      <DSComponent
        name="Dialog"
        importPath="@makeplane/propel/components/dialog"
        description="Modal dialog with header, body and action row. Sizes control its width; density controls padding."
      >
        <DSVariant label="open">
          <Button
            stretch="auto"
            label="Open dialog"
            variant="secondary"
            size="md"
            onClick={() => setDialogOpen(true)}
          />
        </DSVariant>
        <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
          <DialogContent size="md">
            <DialogHeader>
              <DialogHeading>Create project</DialogHeading>
              <DialogDescription>Projects group work items, cycles and modules.</DialogDescription>
              <DialogClose />
            </DialogHeader>
            <DialogBody>
              <p className="text-13 text-secondary">Body content goes here. Keep it scannable and short.</p>
            </DialogBody>
            <DialogActions>
              <DialogClose render={<Button stretch="auto" label="Cancel" variant="secondary" size="md" />} />
              <Button stretch="auto" label="Create" variant="primary" size="md" onClick={() => setDialogOpen(false)} />
            </DialogActions>
          </DialogContent>
        </Dialog>
      </DSComponent>

      <DSComponent
        name="AlertDialog / AlertDialogIcon"
        importPath="@makeplane/propel/components/alert-dialog"
        description="Dialog for destructive or blocking confirmations. The icon sets the tone (danger, warning, info)."
      >
        <DSVariant label="danger">
          <Button
            stretch="auto"
            label="Open alert"
            variant="danger-outline"
            size="md"
            onClick={() => setAlertOpen(true)}
          />
        </DSVariant>
        <DSVariant label="icon tones">
          <AlertDialogIcon variant="danger" />
          <AlertDialogIcon variant="warning" />
          <AlertDialogIcon variant="info" />
        </DSVariant>
        <AlertDialog open={alertOpen} onOpenChange={setAlertOpen}>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogIcon variant="danger" />
              <AlertDialogTitle>Delete this cycle?</AlertDialogTitle>
              <AlertDialogDescription>
                Its work items move back to the backlog. This cannot be undone.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogActions>
              <AlertDialogClose render={<Button stretch="auto" label="Keep it" variant="secondary" size="md" />} />
              <Button stretch="auto" label="Delete" variant="danger" size="md" onClick={() => setAlertOpen(false)} />
            </AlertDialogActions>
          </AlertDialogContent>
        </AlertDialog>
      </DSComponent>

      <DSComponent
        name="ConfirmDialog"
        importPath="@plane/blocks/dialog"
        description="Projia's yes/no confirmation built on Dialog. Variants set the icon and primary action tone."
      >
        <DSVariant label="variant danger">
          <Button
            stretch="auto"
            label="Archive project"
            variant="secondary"
            size="md"
            onClick={() => setConfirmOpen(true)}
          />
        </DSVariant>
        <ConfirmDialog
          isOpen={confirmOpen}
          handleClose={() => setConfirmOpen(false)}
          handleSubmit={() => setConfirmOpen(false)}
          isSubmitting={false}
          title="Archive project"
          content="Archived projects are read-only. You can restore them later."
          primaryButtonText={{ default: "Archive", loading: "Archiving…" }}
          secondaryButtonText="Cancel"
          variant="danger"
        />
      </DSComponent>

      <DSComponent
        name="TypeToConfirmDialog"
        importPath="@plane/blocks/dialog"
        description="Destructive confirmation that requires the user to type the name of the thing being deleted."
      >
        <DSVariant label="danger">
          <Button
            stretch="auto"
            label="Delete project"
            variant="danger"
            size="md"
            onClick={() => setTypeConfirmOpen(true)}
          />
        </DSVariant>
        <TypeToConfirmDialog
          isOpen={typeConfirmOpen}
          onClose={() => setTypeConfirmOpen(false)}
          onConfirm={() => setTypeConfirmOpen(false)}
          title="Delete project"
          description="This permanently deletes the project and all of its work items."
          fields={[
            {
              name: "confirmation",
              label: "Type the project name to confirm",
              expectedValue: "Design System",
              placeholder: "Design System",
            },
          ]}
          confirmLabel="Delete project"
          loadingLabel="Deleting…"
        />
      </DSComponent>

      <DSComponent
        name="Drawer / DrawerPanel"
        importPath="@makeplane/propel/components/drawer"
        description="Edge-anchored panel for detail views and forms. side sets the edge; size sets the width."
      >
        <DSVariant label="side right">
          <Button
            stretch="auto"
            label="Open drawer"
            variant="secondary"
            size="md"
            onClick={() => setDrawerOpen(true)}
          />
        </DSVariant>
        <Drawer open={drawerOpen} onOpenChange={setDrawerOpen}>
          <DrawerPanel side="end" size="md">
            <DrawerHeader>
              <DrawerClose render={<Button stretch="auto" label="Close" variant="ghost" size="sm" />} />
            </DrawerHeader>
            <DrawerBody>
              <DrawerDescription>Detail panel content.</DrawerDescription>
            </DrawerBody>
            <DrawerFooter>
              <Button stretch="auto" label="Done" variant="primary" size="md" onClick={() => setDrawerOpen(false)} />
            </DrawerFooter>
          </DrawerPanel>
        </Drawer>
      </DSComponent>

      <DSComponent
        name="Popover"
        importPath="@makeplane/propel/components/popover"
        description="Floating panel anchored to a trigger. Good for short, contextual content."
      >
        <DSVariant label="trigger">
          <Popover>
            <PopoverTrigger render={<Button stretch="auto" label="Open popover" variant="secondary" size="md" />} />
            <PopoverContent side="bottom" align="start">
              <PopoverBody>
                <PopoverTitle>Filters</PopoverTitle>
                <PopoverDescription>Refine the list by state, priority or assignee.</PopoverDescription>
              </PopoverBody>
            </PopoverContent>
          </Popover>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="PreviewCard"
        importPath="@makeplane/propel/components/preview-card"
        description="Hover card that previews a linked entity without navigating to it."
      >
        <DSVariant label="hover">
          <PreviewCard>
            <PreviewCardTrigger
              render={<Button stretch="auto" label="Hover for preview" variant="ghost" size="md" />}
            />
            <PreviewCardContent side="bottom" align="start">
              <PreviewCardBody>
                <PreviewCardTitle>PLANE-42</PreviewCardTitle>
                <PreviewCardDescription>Design system page, in progress.</PreviewCardDescription>
              </PreviewCardBody>
            </PreviewCardContent>
          </PreviewCard>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="Menu"
        importPath="@makeplane/propel/components/menu"
        description="Action menu opened from a trigger. Supports items, checkbox items, labels, groups and separators."
      >
        <DSVariant label="action menu">
          <Menu>
            <MenuTrigger
              render={
                <Button
                  stretch="auto"
                  label="Actions"
                  variant="secondary"
                  size="md"
                  icon={<Icon icon={MoreHorizontalOutline} />}
                />
              }
            />
            <MenuContent side="bottom" align="start">
              <MenuLabel>Work item</MenuLabel>
              <MenuItem label="Edit" icon={<Icon icon={EditOutline} />} />
              <MenuItem label="Duplicate" icon={<Icon icon={CopyOutline} />} />
              <MenuItem label="Export" icon={<Icon icon={ExportOutline} />} />
              <MenuSeparator />
              <MenuItem label="Delete" variant="danger" icon={<Icon icon={DeleteOutline} />} />
            </MenuContent>
          </Menu>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="ContextMenu"
        importPath="@makeplane/propel/components/context-menu"
        description="Right-click menu anchored at the pointer. Checkbox items and separators are supported."
      >
        <DSVariant label="right-click the box">
          <ContextMenu>
            <ContextMenuTrigger
              render={
                <div className="flex h-20 w-full items-center justify-center rounded-lg border border-dashed border-strong text-13 text-tertiary" />
              }
            >
              Right-click here
            </ContextMenuTrigger>
            <ContextMenuContent side="bottom" align="start">
              <ContextMenuItem label="Open" />
              <ContextMenuCheckboxItem label="Pinned" checked={pinned} onCheckedChange={setPinned} />
              <ContextMenuSeparator />
              <ContextMenuItem label="Delete" variant="danger" />
            </ContextMenuContent>
          </ContextMenu>
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="ContextMenu (blocks)"
        importPath="@plane/blocks/context-menu"
        description="Projia's right-click menu for boards, lists and tables. It takes a parentRef to the element that owns the right-click, and a list of items."
      >
        <DSVariant label="right-click the box">
          <div
            ref={menuTargetRef}
            className="flex h-16 w-full items-center justify-center rounded-lg border border-dashed border-strong text-13 text-tertiary"
          >
            Projia context menu target
          </div>
          <PlaneContextMenu
            parentRef={menuTargetRef}
            items={[
              { key: "open", title: "Open", action: () => {} },
              { key: "copy", title: "Copy link", action: () => {} },
              { key: "delete", title: "Delete", variant: "danger", action: () => {} },
            ]}
          />
        </DSVariant>
      </DSComponent>

      <DSComponent
        name="PortalWrapper"
        importPath="@plane/blocks/portal"
        description="Renders children into a named DOM portal so they escape overflow and stacking contexts. Dialogs and menus use it."
      >
        <DSVariant label="portal">
          <PortalWrapper portalId="context-menu-portal" fallbackToDocument>
            <span className="sr-only">Rendered into the context-menu portal</span>
          </PortalWrapper>
          <span className="text-12 text-tertiary">Portal target: #context-menu-portal (rendered invisibly).</span>
        </DSVariant>
      </DSComponent>
    </DSGroup>
  );
}
