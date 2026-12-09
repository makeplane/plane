/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo } from "react";
// plane imports
import { IS_FAVORITE_MENU_OPEN } from "@plane/constants";
import { setToast } from "@plane/blocks/toast";
import { EPageAccess } from "@plane/types";
import { copyUrlToClipboard } from "@plane/utils";
// hooks
import { useCollaborativePageActions } from "@/hooks/use-collaborative-page-actions";
// store types
import type { TPageInstance } from "@/store/pages/base-page";
// local storage
import useLocalStorage from "./use-local-storage";

export type TPageOperations = {
  toggleLock: () => void;
  toggleAccess: () => void;
  toggleFavorite: () => void;
  openInNewTab: () => void;
  copyLink: () => void;
  duplicate: () => void;
  toggleArchive: () => void;
};

type Props = {
  page: TPageInstance;
};

export const usePageOperations = (
  props: Props
): {
  pageOperations: TPageOperations;
} => {
  const { page } = props;
  // derived values
  const {
    access,
    addToFavorites,
    archived_at,
    duplicate,
    is_favorite,
    is_locked,
    getRedirectionLink,
    removePageFromFavorites,
  } = page;
  // collaborative actions
  const { executeCollaborativeAction } = useCollaborativePageActions(props);
  // local storage
  const { setValue: toggleFavoriteMenu, storedValue: isFavoriteMenuOpen } = useLocalStorage<boolean>(
    IS_FAVORITE_MENU_OPEN,
    false
  );
  // page operations
  const pageOperations: TPageOperations = useMemo(() => {
    const pageLink = getRedirectionLink();

    return {
      copyLink: async () => {
        await copyUrlToClipboard(pageLink);
        setToast({
          type: "success",
          title: "Enlace copiado",
          message: "Se copió el enlace de la página al portapapeles.",
        });
      },
      duplicate: async () => {
        try {
          await duplicate();
          setToast({
            type: "success",
            title: "Listo",
            message: "La página se duplicó correctamente.",
          });
        } catch (_error) {
          setToast({
            type: "error",
            title: "Error",
            message: "No se pudo duplicar la página. Probá de nuevo más tarde.",
          });
        }
      },
      move: async () => {},
      openInNewTab: () => window.open(pageLink, "_blank"),
      toggleAccess: async () => {
        const isNowPrivate = access === EPageAccess.PUBLIC;
        try {
          if (access === EPageAccess.PUBLIC)
            await executeCollaborativeAction({ type: "sendMessageToServer", message: "make-private" });
          else await executeCollaborativeAction({ type: "sendMessageToServer", message: "make-public" });
          setToast({
            type: "success",
            title: "Listo",
            message: isNowPrivate
              ? "La página ahora es privada y pasó a la sección de páginas privadas."
              : "La página ahora es pública y pasó a la sección de páginas públicas.",
          });
        } catch (_error) {
          setToast({
            type: "error",
            title: "Error",
            message: `No se pudo hacer ${isNowPrivate ? "privada" : "pública"} la página. Probá de nuevo.`,
          });
        }
      },
      toggleArchive: async () => {
        if (archived_at) {
          try {
            await executeCollaborativeAction({ type: "sendMessageToServer", message: "unarchive" });
            setToast({
              type: "success",
              title: "Listo",
              message: "La página se restauró correctamente.",
            });
          } catch (_error) {
            setToast({
              type: "error",
              title: "Error",
              message: "No se pudo restaurar la página. Probá de nuevo más tarde.",
            });
          }
        } else {
          try {
            await executeCollaborativeAction({ type: "sendMessageToServer", message: "archive" });
            setToast({
              type: "success",
              title: "Listo",
              message: "La página se archivó correctamente.",
            });
          } catch (_error) {
            setToast({
              type: "error",
              title: "Error",
              message: "No se pudo archivar la página. Probá de nuevo más tarde.",
            });
          }
        }
      },
      toggleFavorite: async () => {
        if (is_favorite) {
          try {
            await removePageFromFavorites();
            setToast({
              type: "success",
              title: "Listo",
              message: "Se quitó la página de favoritos.",
            });
          } catch (_error) {
            setToast({
              type: "error",
              title: "Error",
              message: "No se pudo quitar la página de favoritos. Probá de nuevo más tarde.",
            });
          }
        } else {
          try {
            await addToFavorites();
            if (!isFavoriteMenuOpen) toggleFavoriteMenu(true);
            setToast({
              type: "success",
              title: "Listo",
              message: "Se agregó la página a favoritos.",
            });
          } catch (_error) {
            setToast({
              type: "error",
              title: "Error",
              message: "No se pudo agregar la página a favoritos. Probá de nuevo más tarde.",
            });
          }
        }
      },
      toggleLock: async () => {
        if (is_locked) {
          try {
            await executeCollaborativeAction({ type: "sendMessageToServer", message: "unlock" });
            setToast({
              type: "success",
              title: "Listo",
              message: "La página se desbloqueó correctamente.",
            });
          } catch (_error) {
            setToast({
              type: "error",
              title: "Error",
              message: "No se pudo desbloquear la página. Probá de nuevo más tarde.",
            });
          }
        } else {
          try {
            await executeCollaborativeAction({ type: "sendMessageToServer", message: "lock" });
            setToast({
              type: "success",
              title: "Listo",
              message: "La página se bloqueó correctamente.",
            });
          } catch (_error) {
            setToast({
              type: "error",
              title: "Error",
              message: "No se pudo bloquear la página. Probá de nuevo más tarde.",
            });
          }
        }
      },
    };
  }, [
    access,
    addToFavorites,
    archived_at,
    duplicate,
    executeCollaborativeAction,
    getRedirectionLink,
    is_favorite,
    is_locked,
    isFavoriteMenuOpen,
    removePageFromFavorites,
    toggleFavoriteMenu,
  ]);
  return {
    pageOperations,
  };
};
