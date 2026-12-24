/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Transaction } from "@tiptap/pm/state";
import { ySyncPluginKey } from "@tiptap/y-tiptap";

/**
 * Returns true if the change was synced from another client, which deletes or restores the files itself.
 * The user's own undo and redo also arrive as sync transactions, but are local changes.
 */
export const isRemoteChange = (transactions: readonly Transaction[]): boolean =>
  transactions.some((tr) => {
    const syncMeta = tr.getMeta(ySyncPluginKey);
    return !!syncMeta?.isChangeOrigin && !syncMeta.isUndoRedoOperation;
  });
