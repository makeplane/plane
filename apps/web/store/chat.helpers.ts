/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TChatMessage } from "@plane/types";

const isSame = (a: TChatMessage, b: TChatMessage) =>
  a.id === b.id || (a.client_id === b.client_id && a.sender_id === b.sender_id);

const byTime = (a: TChatMessage, b: TChatMessage) =>
  new Date(a.created_at).getTime() - new Date(b.created_at).getTime() || a.id.localeCompare(b.id);

/** One row per message, oldest first; an incoming copy replaces what is there. */
export function mergeMessages(current: TChatMessage[], incoming: TChatMessage[]): TChatMessage[] {
  const rows = [...current];
  for (const message of incoming) {
    const index = rows.findIndex((row) => isSame(row, message));
    if (index === -1) rows.push(message);
    else rows[index] = message;
  }
  // oxlint-disable-next-line unicorn/no-array-sort -- a copy; toSorted is outside this app's TypeScript lib
  return rows.sort(byTime);
}

export function chatSocketUrl(liveBaseUrl: string, livePath: string, origin: string): string {
  const url = new URL(liveBaseUrl.trim() || origin);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  url.pathname = `${livePath}/chat/`;
  return url.toString();
}

/** What the file picker offers; the server decides for itself. */
export const CHAT_FILE_ACCEPT = ".png,.jpg,.jpeg,.gif,.webp,.pdf,.docx,.xlsx,.pptx,.txt,.csv,.zip";

export const CHAT_MAX_FILES = 5;

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${Number((bytes / (1024 * 1024)).toFixed(1))} MB`;
}
