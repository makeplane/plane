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
  // The last title whose save failed, with the context of whoever wrote it
  private refused: [title: string, context: HocusPocusServerContext] | null = null;

  /**
   * Create a new TitleUpdateManager instance
   */
  constructor(documentName: string, wait: number = 5000) {
    this.documentName = documentName;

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
    this.refused = null;

    // Schedule the update with the debounce manager
    this.debounceManager.schedule(this.updateTitle.bind(this), title, context);
  }

  /**
   * Update the title - will be called by the debounce manager
   */
  private async updateTitle(title: string, context: HocusPocusServerContext, signal?: AbortSignal): Promise<void> {
    // A save that a newer title replaced did not fail
    if (!(await this.save(title, context, signal)) && !signal?.aborted && this.lastTitle === title) {
      this.refused = [title, context];
    }
  }

  /**
   * Saves a title whose save failed once more. Called after a save of the page went through: a page that was locked
   * or archived just after it was renamed may be editable again, and nothing else brings its name up to date.
   */
  async retryRefused(): Promise<void> {
    const refused = this.refused;
    if (!refused) return;
    // Tried once, so a title that Django refuses for another reason is not sent again with every save of the page
    this.refused = null;
    await this.save(...refused);
  }

  /** Whether the title was saved. */
  private async save(title: string, context: HocusPocusServerContext, signal?: AbortSignal): Promise<boolean> {
    const service = getPageService(context.documentType, context);
    if (!service.updatePageProperties) {
      logger.warn(`No updateTitle method found for document ${this.documentName}`);
      return true;
    }

    try {
      await service.updatePageProperties(this.documentName, {
        data: { name: title },
        abortSignal: signal,
      });

      // Clear last title only if it matches what we just updated
      if (this.lastTitle === title) {
        this.lastTitle = null;
      }
      return true;
    } catch (error) {
      const appError = new AppError(error, {
        context: { operation: "updateTitle", documentName: this.documentName },
      });
      logger.error("Error updating title", appError);
      return false;
    }
  }

  /**
   * Force save the current title immediately
   */
  async forceSave(): Promise<void> {
    // Ensure we have the current title
    if (!this.lastTitle) {
      return;
    }

    // Use the debounce manager to flush the operation
    await this.debounceManager.flush(this.updateTitle.bind(this));
  }

  /**
   * Cancel any pending updates
   */
  cancel(): void {
    this.debounceManager.cancel();
    this.lastTitle = null;
    this.refused = null;
  }
}
