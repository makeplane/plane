/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TBlockingWorkItem = {
  id: string;
  name: string;
  sequence_id: number;
  project_id: string;
  project_identifier: string;
};

/** Both sides of one work item's open blocks. A blocker the user may not read comes without its details. */
export type TWorkItemBlocks = {
  blocked_by: (TBlockingWorkItem | { id: null })[];
  blocking: TBlockingWorkItem[];
};

/** Keyed by work item id; items with no open block are left out. */
export type TBlockedWorkItems = Record<string, TWorkItemBlocks>;

export class BlockedWorkItemsService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async list(workspaceSlug: string): Promise<TBlockedWorkItems> {
    return this.get(`/api/workspaces/${workspaceSlug}/blocked-work-items/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
