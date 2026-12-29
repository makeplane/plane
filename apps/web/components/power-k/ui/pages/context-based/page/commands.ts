/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback } from "react";
import { useParams } from "next/navigation";
import {
  ArchiveOutline,
  GlobeOutline,
  LinkOutline,
  LockOutline,
  LockedOutline,
  RestoreOutline,
  StarOffOutline,
  StarOutline,
  UnlockedOutline,
} from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
// plane imports
import { setToast } from "@plane/blocks/toast";
import { EPageAccess } from "@plane/types";
import { copyTextToClipboard } from "@plane/utils";
// components
import type { TPowerKCommandConfig } from "@/components/power-k/core/types";
// plane web imports
import { EPageStoreType, usePageStore } from "@/hooks/store";

export const usePowerKPageContextBasedActions = (): TPowerKCommandConfig[] => {
  // navigation
  const { pageId } = useParams();
  // store hooks
  const { getPageById } = usePageStore(EPageStoreType.PROJECT);
  // derived values
  const page = pageId ? getPageById(pageId.toString()) : null;
  const {
    access,
    archived_at,
    canCurrentUserArchivePage,
    canCurrentUserChangeAccess,
    canCurrentUserFavoritePage,
    canCurrentUserLockPage,
    addToFavorites,
    removePageFromFavorites,
    lock,
    unlock,
    makePrivate,
    makePublic,
    archive,
    restore,
  } = page ?? {};
  const isFavorite = !!page?.is_favorite;
  const isLocked = !!page?.is_locked;
  // translation
  const { t } = useTranslation();

  const showErrorToast = () =>
    setToast({
      type: "error",
      title: t("toast.error"),
      message: t("something_went_wrong_please_try_again"),
    });

  const toggleFavorite = useCallback(() => {
    try {
      if (isFavorite) removePageFromFavorites?.();
      else addToFavorites?.();
    } catch {
      setToast({
        type: "error",
        title: "Some error occurred",
      });
    }
  }, [addToFavorites, removePageFromFavorites, isFavorite]);

  const copyPageUrlToClipboard = useCallback(() => {
    const url = new URL(window.location.href);
    copyTextToClipboard(url.href)
      // oxlint-disable-next-line promise/always-return
      .then(() => {
        setToast({
          type: "success",
          title: t("power_k.contextual_actions.page.copy_url_toast_success"),
        });
      })
      .catch(() => {
        setToast({
          type: "error",
          title: t("power_k.contextual_actions.page.copy_url_toast_error"),
        });
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return [
    {
      id: "toggle_page_lock",
      i18n_title: isLocked ? "power_k.contextual_actions.page.unlock" : "power_k.contextual_actions.page.lock",
      icon: isLocked ? UnlockedOutline : LockedOutline,
      group: "contextual",
      contextType: "page",
      type: "action",
      action: () => {
        if (isLocked)
          unlock?.({
            shouldSync: true,
            recursive: true,
          }).catch(showErrorToast);
        else
          lock?.({
            shouldSync: true,
            recursive: true,
          }).catch(showErrorToast);
      },
      modifierShortcut: "shift+l",
      isEnabled: () => !!canCurrentUserLockPage,
      isVisible: () => !!canCurrentUserLockPage,
      closeOnSelect: true,
    },
    {
      id: "toggle_page_access",
      i18n_title:
        access === EPageAccess.PUBLIC
          ? "power_k.contextual_actions.page.make_private"
          : "power_k.contextual_actions.page.make_public",
      icon: access === EPageAccess.PUBLIC ? LockOutline : GlobeOutline,
      group: "contextual",
      contextType: "page",
      type: "action",
      action: () => {
        if (access === EPageAccess.PUBLIC)
          makePrivate?.({
            shouldSync: true,
          }).catch(showErrorToast);
        else
          makePublic?.({
            shouldSync: true,
          }).catch(showErrorToast);
      },
      modifierShortcut: "shift+a",
      isEnabled: () => !!canCurrentUserChangeAccess,
      isVisible: () => !!canCurrentUserChangeAccess,
      closeOnSelect: true,
    },
    {
      id: "toggle_page_archive",
      i18n_title: archived_at ? "power_k.contextual_actions.page.restore" : "power_k.contextual_actions.page.archive",
      icon: archived_at ? RestoreOutline : ArchiveOutline,
      group: "contextual",
      contextType: "page",
      type: "action",
      action: () => {
        if (archived_at)
          restore?.({
            shouldSync: true,
          }).catch(showErrorToast);
        else
          archive?.({
            shouldSync: true,
          }).catch(showErrorToast);
      },
      modifierShortcut: "shift+r",
      isEnabled: () => !!canCurrentUserArchivePage,
      isVisible: () => !!canCurrentUserArchivePage,
      closeOnSelect: true,
    },
    {
      id: "toggle_page_favorite",
      i18n_title: isFavorite
        ? "power_k.contextual_actions.page.remove_from_favorites"
        : "power_k.contextual_actions.page.add_to_favorites",
      icon: isFavorite ? StarOffOutline : StarOutline,
      group: "contextual",
      contextType: "page",
      type: "action",
      action: () => toggleFavorite(),
      modifierShortcut: "shift+f",
      isEnabled: () => !!canCurrentUserFavoritePage,
      isVisible: () => !!canCurrentUserFavoritePage,
      closeOnSelect: true,
    },
    {
      id: "copy_page_url",
      i18n_title: "power_k.contextual_actions.page.copy_url",
      icon: LinkOutline,
      group: "contextual",
      contextType: "page",
      type: "action",
      action: copyPageUrlToClipboard,
      modifierShortcut: "cmd+shift+,",
      isEnabled: () => true,
      isVisible: () => true,
      closeOnSelect: true,
    },
  ];
};
