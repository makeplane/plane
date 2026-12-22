/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
// services
import { APIService } from "@/services/api.service";

export type TWorkspaceAccessState = "trial" | "paid" | "free" | "locked";

export type TWorkspaceAccessStatus = {
  state: TWorkspaceAccessState;
  trial_ends_at: string | null;
  is_admin: boolean;
};

export class WorkspaceAccessService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async getStatus(workspaceSlug: string): Promise<TWorkspaceAccessStatus> {
    return this.get(`/api/workspaces/${workspaceSlug}/access-status/`)
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
