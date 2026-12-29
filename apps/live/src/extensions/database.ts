/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Database as HocuspocusDatabase } from "@hocuspocus/extension-database";
import type { beforeUnloadDocumentPayload, onDisconnectPayload } from "@hocuspocus/server";
// plane imports
import {
  getAllDocumentFormatsFromDocumentEditorBinaryData,
  getBinaryDataFromDocumentEditorHTMLString,
} from "@plane/editor/server";
import type { TDocumentPayload } from "@plane/types";
import { logger } from "@plane/logger";
// lib
import { AppError } from "@/lib/errors";
import { failedSaves, keepFailedSave, recordFailedSave } from "@/lib/failed-saves";
// services
import { getPageService } from "@/services/page/handler";
// type
import type { FetchPayloadWithContext, StorePayloadWithContext } from "@/types";
import { ForceCloseReason, CloseCode } from "@/types/admin-commands";
import { broadcastError } from "@/utils/broadcast-error";
// force close utility
import { forceCloseDocumentAcrossServers } from "./force-close-handler";
import { Redis } from "./redis";

const fetchDocument = async ({ context, documentName: pageId, instance }: FetchPayloadWithContext) => {
  try {
    const service = getPageService(context.documentType, context);
    // fetch details
    const response = (await service.fetchDescriptionBinary(pageId)) as Buffer;
    const binaryData = new Uint8Array(response);
    // if binary data is empty, convert HTML to binary data
    if (binaryData.byteLength === 0) {
      const pageDetails = await service.fetchDetails(pageId);
      const convertedBinaryData = getBinaryDataFromDocumentEditorHTMLString(
        pageDetails.description_html ?? "<p></p>",
        pageDetails.name
      );
      if (convertedBinaryData) {
        // save the converted binary data back to the database
        try {
          const { contentBinaryEncoded, contentHTML, contentJSON } = getAllDocumentFormatsFromDocumentEditorBinaryData(
            convertedBinaryData,
            true
          );
          const payload: TDocumentPayload = {
            description_binary: contentBinaryEncoded,
            description_html: contentHTML,
            description_json: contentJSON,
          };
          await service.updateDescriptionBinary(pageId, payload);
        } catch (e) {
          const error = new AppError(e);
          logger.error("Failed to save binary after first conversion from html:", error);
        }
        return convertedBinaryData;
      }
    }
    // return binary data
    return binaryData;
  } catch (error) {
    const appError = new AppError(error, { context: { pageId } });
    logger.error("Error in fetching document", appError);

    // Broadcast error to frontend for user document types
    await broadcastError(instance, pageId, "Unable to load the page. Please try refreshing.", "fetch", context);

    throw appError;
  }
};

const storeDocument = async ({ state: pageBinaryData, ...save }: StorePayloadWithContext) => {
  const { context, document, documentName: pageId, instance } = save;
  try {
    const service = getPageService(context.documentType, context);
    // convert binary data to all formats
    const { contentBinaryEncoded, contentHTML, contentJSON } = getAllDocumentFormatsFromDocumentEditorBinaryData(
      pageBinaryData,
      true
    );
    // create payload
    const payload: TDocumentPayload = {
      description_binary: contentBinaryEncoded,
      description_html: contentHTML,
      description_json: contentJSON,
    };
    await service.updateDescriptionBinary(pageId, payload);
    failedSaves.delete(document);
  } catch (error) {
    const appError = new AppError(error, { context: { pageId } });
    logger.error("Error in updating document:", appError);

    // Check error types
    const isContentTooLarge = appError.statusCode === 413;
    // Django ERROR_CODES: PAGE_LOCKED = 4701, PAGE_ARCHIVED = 4702
    const isPageLocked = appError.statusCode === 400 && appError.errorCode === 4701;
    const isPageArchived = appError.statusCode === 400 && appError.errorCode === 4702;

    // Determine if we should disconnect and unload
    const shouldDisconnect = isContentTooLarge;

    // Determine error message and code
    let errorMessage: string;
    let errorCode: "content_too_large" | "page_locked" | "page_archived" | undefined;

    if (isContentTooLarge) {
      errorMessage = "Document is too large to save. Please reduce the content size.";
      errorCode = "content_too_large";
    } else if (isPageLocked) {
      errorMessage = "This page is locked and cannot be edited.";
      errorCode = "page_locked";
    } else if (isPageArchived) {
      errorMessage = "This page is archived and cannot be edited.";
      errorCode = "page_archived";
    } else {
      errorMessage = "Unable to save the page. Please try again.";
    }

    // Broadcast error to frontend for user document types, once for a save that is retried until it works
    if (shouldDisconnect || !failedSaves.get(document)?.error) {
      await broadcastError(instance, pageId, errorMessage, "store", context, errorCode, shouldDisconnect);
    }

    // If we should disconnect, close connections and unload document
    if (shouldDisconnect) {
      // Map error code to ForceCloseReason with proper types
      const reason =
        errorCode === "content_too_large" ? ForceCloseReason.DOCUMENT_TOO_LARGE : ForceCloseReason.CRITICAL_ERROR;

      const closeCode = errorCode === "content_too_large" ? CloseCode.DOCUMENT_TOO_LARGE : CloseCode.FORCE_CLOSE;

      // force close connections and unload document
      failedSaves.delete(document);
      await forceCloseDocumentAcrossServers(instance, pageId, reason, closeCode);

      // Don't throw after force close - document is already unloaded
      // Throwing would cause hocuspocus's finally block to access the null document
      return;
    }

    recordFailedSave(save, appError);
    // The Redis extension only gives its save lock back after a successful save, and skips every save until it expires.
    await instance.configuration.extensions.find((ext) => ext instanceof Redis)?.afterStoreDocument(save);
    // An error with a message leaves Hocuspocus 3.4.4 waiting for this save forever, so that it never saves the page
    // again. One without a message ends the save, and the next one saves everything.
    // oxlint-disable-next-line preserve-caught-error -- the original request error can hold the user's cookie
    throw new Error("", { cause: appError });
  }
};

export class Database extends HocuspocusDatabase {
  constructor() {
    super({ fetch: fetchDocument, store: storeDocument });
  }

  async onDisconnect({ document }: onDisconnectPayload) {
    keepFailedSave(document);
  }

  /** Throwing keeps the page in memory. Must run before TitleSyncExtension's hook, which ends its title updates. */
  async beforeUnloadDocument({ document }: beforeUnloadDocumentPayload) {
    if (failedSaves.has(document)) throw new Error("");
  }
}
