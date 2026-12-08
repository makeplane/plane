/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { isValidElement, useCallback, useMemo, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import {
  AddOutline,
  ArchiveOutline,
  CopyOutline,
  CornerLeftUpOutline,
  CornerRightDownOutline,
  DeleteOutline,
  ExportOutline,
  GlobeOutline,
  LinkOutline,
  LockOutline,
  LockedOutline,
  MoreHorizontalOutline,
  NewTabOutline,
  RestoreOutline,
  UnlockedOutline,
} from "@makeplane/propel/icons";
// constants
import { EPageAccess } from "@plane/constants";
// plane ui
import { useTranslation } from "@plane/i18n";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
import type { TContextMenuItem } from "@plane/blocks/context-menu";
import { ContextMenu, getRenderableItems, resolveItemVariant } from "@plane/blocks/context-menu";
import { setToast } from "@plane/blocks/toast";
// components
import { DeletePageModal } from "@/components/pages/modals/delete-page-modal";
import { MovePageUnderModal } from "@/components/pages/modals/move-page-under-modal";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
import { usePageOperations } from "@/hooks/use-page-operations";
// plane web hooks
import type { EPageStoreType } from "@/hooks/store";
import { usePageStore } from "@/hooks/store";
import { usePageFlag } from "@/hooks/use-page-flag";
// store types
import type { TPageInstance } from "@/store/pages/base-page";

export type TPageActions =
  | "full-screen"
  | "sticky-toolbar"
  | "copy-markdown"
  | "toggle-lock"
  | "toggle-access"
  | "open-in-new-tab"
  | "copy-link"
  | "make-a-copy"
  | "archive-restore"
  | "delete"
  | "version-history"
  | "export"
  | "move"
  | "add-subpage"
  | "move-under"
  | "move-to-top-level";

type Props = {
  extraOptions?: (TContextMenuItem & { key: TPageActions })[];
  optionsOrder: TPageActions[];
  page: TPageInstance;
  parentRef?: React.RefObject<HTMLElement | null>;
  storeType: EPageStoreType;
};

export const PageActions = observer(function PageActions(props: Props) {
  const { extraOptions, optionsOrder, page, parentRef, storeType } = props;
  // plane hooks
  const { t } = useTranslation();
  // states
  const [deletePageModal, setDeletePageModal] = useState(false);
  // the cross-project move dialog is not part of this edition; only the setter is wired
  const [, setMovePageModal] = useState(false);
  const [movePageUnderModal, setMovePageUnderModal] = useState(false);
  // router
  const router = useAppRouter();
  // store hooks
  const { createPage, canCurrentUserCreatePage } = usePageStore(storeType);
  // params
  const { workspaceSlug } = useParams();
  // page flag
  const { isMovePageEnabled } = usePageFlag({
    workspaceSlug: workspaceSlug?.toString() ?? "",
  });
  // page operations
  const { pageOperations } = usePageOperations({
    page,
  });
  // derived values
  const {
    access,
    archived_at,
    is_locked,
    parent,
    canCurrentUserEditPage,
    canCurrentUserArchivePage,
    canCurrentUserChangeAccess,
    canCurrentUserDeletePage,
    canCurrentUserDuplicatePage,
    canCurrentUserLockPage,
    canCurrentUserMovePage,
  } = page;
  // moving changes the page itself, so it follows the same rules as editing it
  const canChangeParent = canCurrentUserEditPage && !archived_at && !is_locked;
  const handleSetParent = useCallback(
    async (parentId: string | null) => {
      try {
        await page.setParent(parentId);
      } catch (error) {
        const message = (error as { error?: string } | undefined)?.error;
        setToast({ type: "error", title: "Error!", message: message || "Page could not be moved. Please try again." });
      }
    },
    [page]
  );
  // menu items
  const MENU_ITEMS = useMemo(
    function MENU_ITEMS() {
      const menuItems: (TContextMenuItem & { key: TPageActions })[] = [
        {
          key: "add-subpage",
          action: async () => {
            if (!page.id) return;
            try {
              // a subpage starts with its parent's access so a private page's subpage stays private
              const subpage = await createPage({ parent: page.id, access });
              if (subpage?.id) router.push(`/${workspaceSlug}/projects/${page.project_ids?.[0]}/pages/${subpage.id}`);
            } catch (error) {
              const message = (error as { error?: string } | undefined)?.error;
              setToast({
                type: "error",
                title: "Error!",
                message: message || "Subpage could not be created. Please try again.",
              });
            }
          },
          title: "Add subpage",
          icon: AddOutline,
          shouldRender: canCurrentUserCreatePage && canCurrentUserEditPage && !archived_at,
        },
        {
          key: "move-under",
          action: () => setMovePageUnderModal(true),
          title: "Move under page",
          icon: CornerRightDownOutline,
          shouldRender: canChangeParent,
        },
        {
          key: "move-to-top-level",
          action: () => {
            handleSetParent(null);
          },
          title: "Move to top level",
          icon: CornerLeftUpOutline,
          shouldRender: canChangeParent && !!parent,
        },
        {
          key: "toggle-lock",
          action: () => {
            pageOperations.toggleLock();
          },
          title: is_locked ? "Unlock" : "Lock",
          icon: is_locked ? UnlockedOutline : LockedOutline,
          shouldRender: canCurrentUserLockPage,
        },
        {
          key: "toggle-access",
          action: () => {
            pageOperations.toggleAccess();
          },
          title: access === EPageAccess.PUBLIC ? "Make private" : "Make public",
          icon: access === EPageAccess.PUBLIC ? LockOutline : GlobeOutline,
          shouldRender: canCurrentUserChangeAccess && !archived_at,
        },
        {
          key: "open-in-new-tab",
          action: pageOperations.openInNewTab,
          title: "Open in new tab",
          icon: NewTabOutline,
          shouldRender: true,
        },
        {
          key: "copy-link",
          action: pageOperations.copyLink,
          title: "Copy link",
          icon: LinkOutline,
          shouldRender: true,
        },
        {
          key: "make-a-copy",
          action: () => {
            pageOperations.duplicate();
          },
          title: "Make a copy",
          icon: CopyOutline,
          shouldRender: canCurrentUserDuplicatePage,
        },
        {
          key: "archive-restore",
          action: () => {
            pageOperations.toggleArchive();
          },
          title: archived_at ? "Restore" : "Archive",
          icon: archived_at ? RestoreOutline : ArchiveOutline,
          shouldRender: canCurrentUserArchivePage,
        },
        {
          key: "delete",
          action: () => {
            setDeletePageModal(true);
          },
          title: "Delete",
          icon: DeleteOutline,
          shouldRender: canCurrentUserDeletePage && !!archived_at,
        },
        {
          key: "move",
          action: () => setMovePageModal(true),
          title: "Move",
          icon: ExportOutline,
          shouldRender: canCurrentUserMovePage && isMovePageEnabled,
        },
      ];
      if (extraOptions) {
        menuItems.push(...extraOptions);
      }
      return menuItems;
    },
    [
      extraOptions,
      page,
      createPage,
      canCurrentUserCreatePage,
      canCurrentUserEditPage,
      canChangeParent,
      handleSetParent,
      parent,
      router,
      workspaceSlug,
      is_locked,
      canCurrentUserLockPage,
      access,
      canCurrentUserChangeAccess,
      archived_at,
      canCurrentUserDuplicatePage,
      canCurrentUserArchivePage,
      canCurrentUserDeletePage,
      canCurrentUserMovePage,
      isMovePageEnabled,
      pageOperations,
    ]
  );
  // arrange options
  const arrangedOptions = useMemo<(TContextMenuItem & { key: TPageActions })[]>(
    () =>
      optionsOrder
        .map((key) => MENU_ITEMS.find((item) => item.key === key))
        .filter((item): item is TContextMenuItem & { key: TPageActions } => !!item),
    [optionsOrder, MENU_ITEMS]
  );

  return (
    <>
      <DeletePageModal
        isOpen={deletePageModal}
        onClose={() => setDeletePageModal(false)}
        page={page}
        storeType={storeType}
      />
      <MovePageUnderModal
        isOpen={movePageUnderModal}
        onClose={() => setMovePageUnderModal(false)}
        page={page}
        storeType={storeType}
      />
      {parentRef && <ContextMenu parentRef={parentRef} items={arrangedOptions} />}
      <Menu>
        <MenuTrigger
          render={
            <IconButton
              variant="ghost"
              size="sm"
              aria-label={t("aria_labels.common.more_actions")}
              icon={<Icon icon={MoreHorizontalOutline} />}
              // the list row is a link: keep the trigger from navigating or bubbling to it
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") e.stopPropagation();
              }}
            />
          }
        />
        <MenuContent side="bottom" align="end">
          {getRenderableItems(arrangedOptions).map((item) => (
            <MenuItem
              key={item.key}
              variant={resolveItemVariant(item)}
              label={item.title ?? ""}
              description={item.description}
              icon={item.icon && <Icon icon={item.icon} />}
              // `customContent` (the full-width / sticky-toolbar switches) sits at the row's inline end.
              trailing={isValidElement(item.customContent) ? item.customContent : undefined}
              disabled={item.disabled}
              closeOnClick={item.closeOnClick}
              onClick={(e) => {
                e.stopPropagation();
                item.action?.();
              }}
            />
          ))}
        </MenuContent>
      </Menu>
    </>
  );
});
