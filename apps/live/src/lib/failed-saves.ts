/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Document, Hocuspocus, onStoreDocumentPayload } from "@hocuspocus/server";
import { logger } from "@plane/logger";
import { authorizePage } from "@/lib/auth";
import type { HocusPocusServerContext } from "@/types";

const FIRST_RETRY_MS = 2_000;
const MAX_RETRY_MS = 5 * 60_000;
/** How long a page that cannot be saved stays in memory after the last person left. */
export const KEEP_UNSAVED_MS = 24 * 60 * 60_000;

/**
 * `skipped`: the last save did not run, because another server was saving the page. `error`: the last refusal, if any.
 * `keepUntil`: when the page may be unloaded unsaved, if nobody has it open by then.
 */
type TFailedSave = { save: onStoreDocumentPayload; skipped: boolean; error?: unknown; keepUntil: number };

/**
 * Pages whose last save failed. A page in here is not unloaded (see Database), so whoever opens it next gets the
 * unsaved changes, and it is saved again until that works.
 * shortcut: held in this server's memory, so a restart loses it; move it to Redis if that turns out to matter.
 */
export const failedSaves = new WeakMap<Document, TFailedSave>();

export const recordFailedSave = (save: onStoreDocumentPayload, error?: unknown) => {
  const known = failedSaves.get(save.document);
  const last = { save, skipped: error === undefined, error: error ?? known?.error };
  if (known) {
    // A retry that fails again does not keep the page any longer
    Object.assign(known, last);
    return;
  }
  const failed: TFailedSave = { ...last, keepUntil: Date.now() + KEEP_UNSAVED_MS };
  failedSaves.set(save.document, failed);
  scheduleRetry(failed, FIRST_RETRY_MS);
};

/** Someone left the page, maybe after changing it, so it is kept for another day from now. */
export const keepFailedSave = (document: Document) => {
  const failed = failedSaves.get(document);
  if (failed) failed.keepUntil = Date.now() + KEEP_UNSAVED_MS;
};

const scheduleRetry = (failed: TFailedSave, delay: number) => {
  const retry = async () => {
    const { document, instance } = failed.save;
    if (failedSaves.get(document) !== failed || instance.documents.get(document.name) !== document) return;
    if (document.getConnectionsCount() === 0 && Date.now() >= failed.keepUntil) {
      logger.error(`Unloading page ${document.name} with changes that could not be saved`, failed.error);
      failedSaves.delete(document);
      await instance.unloadDocument(document);
      return;
    }
    await retrySave(document);
    scheduleRetry(failed, Math.min(delay * 2, MAX_RETRY_MS));
  };
  // Shutdown saves what is left itself (see drainCollaborationServer), so this need not keep the process alive.
  setTimeout(() => void retry(), delay).unref();
};

/** Saves a page whose last save failed, unless a newer save is already on its way. */
export const retrySave = async (document: Document) => {
  const failed = failedSaves.get(document);
  if (!failed || failed.save.instance.debouncer.isDebounced(`onStoreDocument-${document.name}`)) return;
  const { instance } = failed.save;
  try {
    // A save that was only skipped stays in the name of whoever made the changes.
    if (failed.error && (await saveAsEditor(instance, document))) return;
    // Nobody here may edit the page, but whoever edited it last may be allowed to again.
    await instance.storeDocumentHooks(document, failed.save, true);
  } catch (error) {
    logger.error(`Retrying to save page ${document.name} failed`, error);
  }
};

/** Saves the page now as someone who has it open, after asking again whether they may edit it. */
export const saveAsEditor = async (instance: Hocuspocus, document: Document): Promise<boolean> => {
  for (const connection of document.getConnections()) {
    const context = connection.context as HocusPocusServerContext;
    if (!context.canEdit) continue;
    try {
      // oxlint-disable-next-line no-await-in-loop -- the first one who may edit is enough
      const access = await authorizePage(context, document.name);
      if (access.read_only || access.frozen) continue;
    } catch {
      continue; // Already logged.
    }
    // oxlint-disable-next-line no-await-in-loop -- returns right after
    await instance.storeDocumentHooks(
      document,
      {
        clientsCount: document.getConnectionsCount(),
        context,
        document,
        documentName: document.name,
        instance,
        requestHeaders: connection.request.headers,
        requestParameters: new URLSearchParams(connection.request.url?.split("?")[1]),
        socketId: connection.socketId,
        transactionOrigin: connection,
      },
      true
    );
    return true;
  }
  return false;
};
