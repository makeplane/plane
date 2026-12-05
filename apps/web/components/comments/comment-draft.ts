/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import debounce from "lodash-es/debounce";
import { storage } from "@/lib/local-storage";

type CommentDraft = {
  html: string;
  assetIds: string[];
};

// A replacement composer can render before the previous composer's cleanup flushes.
const pendingDrafts = new Map<string, CommentDraft>();

export function createCommentDraft(key: string) {
  let lastSaved: string | undefined;
  let initial = pendingDrafts.get(key);
  try {
    lastSaved = initial ? JSON.stringify(initial) : storage.get(key);
    if (!initial && lastSaved) {
      const parsed: unknown = JSON.parse(lastSaved);
      if (
        parsed &&
        typeof parsed === "object" &&
        "html" in parsed &&
        typeof parsed.html === "string" &&
        "assetIds" in parsed &&
        Array.isArray(parsed.assetIds) &&
        parsed.assetIds.every((id): id is string => typeof id === "string")
      ) {
        initial = { html: parsed.html, assetIds: parsed.assetIds };
      }
    }
  } catch {
    // Malformed or unavailable storage must not prevent commenting.
  }

  const write = (draft: CommentDraft) => {
    const serialized = JSON.stringify(draft);
    storage.set(key, serialized);
    lastSaved = serialized;
  };

  let queued: CommentDraft | undefined;
  const save = debounce(
    (draft: CommentDraft) => {
      if (pendingDrafts.get(key) !== draft) return;
      pendingDrafts.delete(key);
      try {
        write(draft);
      } catch {
        // The editor still holds the draft when storage is unavailable or full.
      }
    },
    350,
    { maxWait: 1000 }
  );

  return {
    initial,
    save: (draft: CommentDraft) => {
      queued = draft;
      pendingDrafts.set(key, draft);
      save(draft);
    },
    flush: () => void save.flush(),
    updateIfCurrent: (draft: CommentDraft) => {
      save.flush();
      try {
        if (!pendingDrafts.has(key) && storage.get(key) === lastSaved) write(draft);
      } catch {
        // Storage can become unavailable after the composer has opened.
      }
    },
    clear: () => {
      save.cancel();
      if (queued && pendingDrafts.get(key) === queued) pendingDrafts.delete(key);
      try {
        // A post finishing in an old composer must not remove a newer saved draft.
        if (lastSaved !== undefined && storage.get(key) === lastSaved) {
          storage.remove(key);
          lastSaved = undefined;
        }
      } catch {
        // Storage can become unavailable after the composer has opened.
      }
    },
  };
}
