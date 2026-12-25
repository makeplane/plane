/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";

// storage may be full or switched off; typing must go on either way
const read = (key: string) => {
  try {
    return localStorage.getItem(key) ?? "";
  } catch {
    return "";
  }
};

const write = (key: string, text: string) => {
  try {
    if (text) localStorage.setItem(key, text);
    else localStorage.removeItem(key);
  } catch {
    // the text stays on the screen
  }
};

export const draftKey = (userId: string, workspaceSlug: string, conversationId: string | null) =>
  `ai_draft_${userId}_${workspaceSlug}_${conversationId ?? "new"}`;

/** A message being written, saved in the browser at every keystroke so a reload or lost network keeps it. */
export function useDraft(key: string) {
  const [draft, setDraft] = useState(() => ({ key, text: read(key) }));
  // another chat was opened
  if (draft.key !== key) setDraft({ key, text: read(key) });

  const setText = (text: string) => {
    write(key, text);
    setDraft({ key, text });
  };

  /** Forgets ``sent``, unless more has been typed since. */
  const clear = (sent: string) => {
    if (read(key) === sent) write(key, "");
    setDraft((current) => (current.text === sent ? { ...current, text: "" } : current));
  };

  return { text: draft.key === key ? draft.text : read(key), setText, clear };
}
