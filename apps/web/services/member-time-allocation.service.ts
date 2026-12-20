/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
// services
import { APIService } from "@/services/api.service";

export type TTimeAllocationProject = {
  project_id: string;
  project_name: string;
  percent: number;
};

/** One member's planned time: the sum of their shares on every active project, with each share listed. */
export type TMemberTimeAllocation = {
  member_id: string;
  total: number;
  projects: TTimeAllocationProject[];
};

export class MemberTimeAllocationService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async workspaceSummary(workspaceSlug: string): Promise<{ results: TMemberTimeAllocation[] }> {
    return this.get(`/api/workspaces/${workspaceSlug}/time-allocation/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
