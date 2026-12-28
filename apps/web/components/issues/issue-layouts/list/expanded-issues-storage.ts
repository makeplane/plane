/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { getValueFromLocalStorage, setValueIntoLocalStorage } from "@plane/hooks";
import { getIssueBlockId } from "../utils";

// keys of the list rows whose sub-work items are expanded in the list layout
const EXPANDED_BLOCKS_STORAGE_KEY = "list_layout_expanded_issue_blocks";
// keeps the stored value bounded; the least recently expanded rows are dropped first
const MAX_PERSISTED_BLOCKS = 100;

// one key per row: a work item can be listed under several groups, and both on its own and nested under its parent
export const getExpandedBlockKey = (issueId: string, groupId: string, nestingLevel: number) =>
  `${getIssueBlockId(issueId, groupId)}_${nestingLevel}`;

// read on every call instead of cached, so rows opened from another tab are picked up
const readExpandedBlockKeys = (): string[] => {
  try {
    const keys = getValueFromLocalStorage(EXPANDED_BLOCKS_STORAGE_KEY, []);
    return Array.isArray(keys) ? keys : [];
  } catch {
    // local storage can be unavailable (blocked site data, private mode): behave as if nothing was persisted
    return [];
  }
};

export const isIssueBlockExpanded = (blockKey: string): boolean => readExpandedBlockKeys().includes(blockKey);

export const persistIssueBlockExpandedState = (blockKey: string, isExpanded: boolean) => {
  const keys = readExpandedBlockKeys().filter((key) => key !== blockKey);
  if (isExpanded) keys.push(blockKey);
  setValueIntoLocalStorage(EXPANDED_BLOCKS_STORAGE_KEY, keys.slice(-MAX_PERSISTED_BLOCKS));
};
