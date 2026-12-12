/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { logger } from "@plane/logger";
import { AppError } from "@/lib/errors";
import { getPageService } from "@/services/page/handler";
import type { HocusPocusServerContext } from "@/types";
import { DebounceManager } from "./debounce";

/**
 * Manages title update operations for a single document
 * Handles debouncing, aborting, and force saving title updates
 */
export class TitleUpdateManager {
  private documentName: string;
  private debounceManager: DebounceManager;
  private lastTitle: string | null = null;
  private onSaved?: () => void;

  /**
   * Create a new TitleUpdateManager instance
   * onSaved runs each time the latest pending title has been stored
   */
  constructor(documentName: string, wait: number = 5000, onSaved?: () => void) {
    this.documentName = documentName;
    this.onSaved = onSaved;

    // Set up debounce manager with logging
    this.debounceManager = new DebounceManager({
      wait,
      logPrefix: `TitleManager[${documentName.substring(0, 8)}]`,
    });
  }

  /**
   * Schedule a debounced title update, saved with the context of the connection that made the change
   */
  scheduleUpdate(title: string, context: HocusPocusServerContext): void {
    // Store the latest title
    this.lastTitle = title;

    // Schedule the update with the debounce manager
    this.debounceManager.schedule(this.updateTitle.bind(this), title, context);
  }

  /**
   * Update the title - will be called by the debounce manager
   */
  private async updateTitle(title: string, context: HocusPocusServerContext, signal?: AbortSignal): Promise<void> {
    const service = getPageService(context.documentType, context);
    if (!service.updatePageProperties) {
      logger.warn(`No updateTitle method found for document ${this.documentName}`);
      // This document type has no title to save, so there is nothing left to flush
      if (this.lastTitle === title) {
        this.lastTitle = null;
      }
      return;
    }

    try {
      await service.updatePageProperties(this.documentName, {
        data: { name: title },
        abortSignal: signal,
      });

      // Clear last title only if it matches what we just updated
      if (this.lastTitle === title) {
        this.lastTitle = null;
        this.onSaved?.();
      }
    } catch (error) {
      const appError = new AppError(error, {
        context: { operation: "updateTitle", documentName: this.documentName },
      });
      logger.error("Error updating title", appError);
      // Rethrow so the debounce manager keeps the pending title and retries it
      throw error;
    }
  }

  /**
   * Force save the current title immediately
   * Rejects if the title is still unsaved afterwards, so the unload fails instead of dropping the edit
   */
  async forceSave(): Promise<void> {
    // Ensure we have the current title
    if (this.lastTitle === null) {
      return;
    }

    // Use the debounce manager to flush the operation
    await this.debounceManager.flush(this.updateTitle.bind(this));

    if (this.lastTitle !== null) {
      throw new AppError(`Title for document ${this.documentName} was not saved`, {
        context: { operation: "forceSave", documentName: this.documentName },
      });
    }
  }

  /**
   * Cancel any pending updates
   */
  cancel(): void {
    this.debounceManager.cancel();
    this.lastTitle = null;
  }
}
