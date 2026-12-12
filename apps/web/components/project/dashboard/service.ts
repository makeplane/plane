/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TStateGroupKey = "backlog" | "unstarted" | "started" | "completed" | "cancelled";

export type TPriorityKey = "urgent" | "high" | "medium" | "low" | "none";

/** Work item figures of a project, as the dashboard endpoint sends them. */
export type TProjectDashboard = Record<TStateGroupKey, number> & {
  total: number;
  overdue: number;
  /** Whole percent of the work that was not cancelled. */
  progress: number;
  priority: Record<TPriorityKey, number>;
};

export class ProjectDashboardService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  /** Rejects with the response body, so callers can read its `code`. */
  async retrieve(workspaceSlug: string, projectId: string): Promise<TProjectDashboard> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/dashboard/`)
      .then((response) => response?.data as TProjectDashboard)
      .catch((error) => {
        throw error?.response?.data ?? error;
      });
  }
}
