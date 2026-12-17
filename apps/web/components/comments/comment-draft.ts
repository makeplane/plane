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
const posting = new Set<string>();
type SubmissionListener = (isPosting: boolean, submitted?: CommentDraft) => void;
const listeners = new Map<string, Set<SubmissionListener>>();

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

  let queued = pendingDrafts.get(key);
  const persist = () => {
    const draft = pendingDrafts.get(key);
    if (draft && draft === queued) {
      try {
        write(draft);
        pendingDrafts.delete(key);
      } catch {
        // The editor still holds the draft when storage is unavailable or full.
      }
    }
  };
  const save = debounce(persist, 350, { maxWait: 1000 });
  const flush = () => {
    save.cancel();
    persist();
  };

  return {
    initial,
    save: (draft: CommentDraft) => {
      queued = draft;
      pendingDrafts.set(key, draft);
      save();
    },
    flush,
    isPosting: () => posting.has(key),
    subscribe: (listener: SubmissionListener) => {
      const subscribers = listeners.get(key) ?? new Set<SubmissionListener>();
      listeners.set(key, subscribers);
      subscribers.add(listener);
      listener(posting.has(key));
      return () => {
        subscribers.delete(listener);
        if (!subscribers.size) listeners.delete(key);
      };
    },
    beginSubmission: () => {
      if (posting.has(key)) return;
      posting.add(key);
      listeners.get(key)?.forEach((listener) => listener(true));
      return (submitted?: CommentDraft) => {
        posting.delete(key);
        listeners.get(key)?.forEach((listener) => listener(false, submitted));
      };
    },
    updateIfCurrent: (draft: CommentDraft) => {
      flush();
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
