/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR, { mutate } from "swr";
import { BlockedWorkItemsService, type TWorkItemBlocks } from "./blocked-work-items.service";

const service = new BlockedWorkItemsService();

const NO_BLOCKS: TWorkItemBlocks = { blocked_by: [], blocking: [] };

const blockedWorkItemsKey = (workspaceSlug: string) => `BLOCKED_WORK_ITEMS_${workspaceSlug}`;

/** What one work item waits for and what waits for it. Every card shares a single request per workspace. */
export const useWorkItemBlockers = (workspaceSlug: string | undefined, issueId: string) => {
  const { data } = useSWR(
    workspaceSlug ? blockedWorkItemsKey(workspaceSlug) : null,
    workspaceSlug ? () => service.list(workspaceSlug) : null
  );
  return data?.[issueId] ?? NO_BLOCKS;
};

/** Call after anything that can block or release a work item. */
export const refreshBlockedWorkItems = (workspaceSlug: string) => {
  void mutate(blockedWorkItemsKey(workspaceSlug));
};
