/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useRef } from "react";
import { debounce } from "lodash-es";

const DRAFT_PREFIX = "plane:draft:";
const SAVE_DEBOUNCE_MS = 500;

/**
 * Builds a localStorage key for a draft, scoped by workspace, entity type and entity id.
 * @param workspaceSlug - The workspace slug
 * @param entityType - The type of entity (e.g. "comment", "work-item")
 * @param entityId - The entity id (e.g. work item id, or "new" for creation forms)
 * @param field - The field within the entity (e.g. "comment_html", "title")
 */
const getDraftKey = (workspaceSlug: string, entityType: string, entityId: string, field: string) =>
  `${DRAFT_PREFIX}${workspaceSlug}:${entityType}:${entityId}:${field}`;

/**
 * Synchronously reads a saved draft from localStorage.
 * Returns null if no draft exists or the content is empty.
 */
export function getStoredDraft(
  workspaceSlug: string,
  entityType: string,
  entityId: string,
  field: string
): string | null {
  try {
    const key = getDraftKey(workspaceSlug, entityType, entityId, field);
    const saved = localStorage.getItem(key);
    if (saved && saved.trim() !== "" && saved !== "<p></p>") {
      return saved;
    }
  } catch {
    // localStorage may be unavailable (private browsing, etc.)
  }
  return null;
}

type TUseLocalStorageDraftOptions = {
  /** The workspace slug, used to scope the draft key */
  workspaceSlug: string;
  /** The type of entity this draft belongs to */
  entityType: string;
  /** The entity id, or "new" for creation forms */
  entityId: string;
  /** The field name within the entity */
  field: string;
  /** The current value to persist */
  value: string | undefined;
  /** Whether draft persistence is enabled (default: true) */
  enabled?: boolean;
};

/**
 * Persists a text field to localStorage with debounced writes and clears it
 * on demand (e.g. after a successful submit).
 *
 * Drafts are scoped by workspace, entity type, entity id and field so that
 * multiple forms can coexist without clobbering each other.
 *
 * Use `getStoredDraft` to read the initial value synchronously before the
 * form initializes.
 */
export function useLocalStorageDraft({
  workspaceSlug,
  entityType,
  entityId,
  field,
  value,
  enabled = true,
}: TUseLocalStorageDraftOptions) {
  const draftKey = getDraftKey(workspaceSlug, entityType, entityId, field);

  // Debounced save function
  const debouncedSave = useRef(
    debounce((key: string, val: string) => {
      try {
        if (val && val.trim() !== "" && val !== "<p></p>") {
          localStorage.setItem(key, val);
        } else {
          localStorage.removeItem(key);
        }
      } catch {
        // localStorage may be unavailable or full
      }
    }, SAVE_DEBOUNCE_MS)
  );

  // Save on value change
  useEffect(() => {
    if (!enabled) return;
    debouncedSave.current(draftKey, value ?? "");
  }, [value, draftKey, enabled]);

  // Cancel any pending save on unmount
  useEffect(() => {
    const save = debouncedSave.current;
    return () => {
      save.cancel();
    };
  }, []);

  // Clear the draft (e.g. after successful submit)
  const clearDraft = useCallback(() => {
    try {
      localStorage.removeItem(draftKey);
    } catch {
      // localStorage may be unavailable
    }
  }, [draftKey]);

  return { clearDraft };
}
