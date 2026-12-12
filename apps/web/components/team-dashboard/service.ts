/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
// services
import { APIService } from "@/services/api.service";

export type TEstimateView = "points" | "time" | "cost" | "categories";
export type TViewState = "ok" | "no_attribute" | "not_available";

/** Estimated and spent over the `measured` delivered items that have both. */
export type TComparison = { estimated: number; spent: number; measured: number };

export type TTeamFigures = {
  delivered: number;
  with_due_date: number;
  on_time: number;
  overdue: number;
  /** null when time cannot be logged in this workspace */
  logged_seconds: number | null;
  points: TComparison;
  /** in hours */
  time: TComparison;
  cost: (TComparison & { currency: string })[];
  categories: Record<string, number>;
};

export type TTeamDashboard = {
  from: string;
  to: string;
  /** everyone together: the team rows cannot be added up, as people and work items are shared */
  overall: {
    delivered: number;
    weeks: { start: string; end: string; delivered: number }[];
    categories: Record<string, number>;
  };
  teams: { id: string; name: string; member_ids: string[]; figures: TTeamFigures }[];
  members: { id: string; display_name: string; avatar_url: string; figures: TTeamFigures }[];
  views: Record<TEstimateView, TViewState>;
  logged_time: boolean;
  category_values: string[];
};

export class TeamDashboardService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  /** Rejects with the response status and body, so callers can tell the refusals apart. */
  async retrieve(workspaceSlug: string, params: { from: string; to: string }): Promise<TTeamDashboard> {
    return this.get(`/api/workspaces/${workspaceSlug}/team-dashboard/`, { params })
      .then((response) => response?.data as TTeamDashboard)
      .catch((error) => {
        throw { ...error?.response?.data, status: error?.response?.status };
      });
  }
}
