/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TCompanyDashboardDays = 30 | 90;

export type TCompanyWorkspace = { slug: string; name: string };

export type TCompanyProjectRow = {
  id: string;
  name: string;
  identifier: string;
  workspace_slug: string;
  /** false for a project the viewer has not joined, which they cannot open. */
  is_member: boolean;
  progress: number;
  open: number;
  overdue: number;
  delivered: number;
  /** null when the project's estimates cannot be measured. */
  accuracy: { measured: number; accurate_percent: number | null } | null;
};

export type TCompanyMemberRow = {
  id: string;
  display_name: string;
  avatar_url: string;
  delivered: number;
  on_time: number;
  with_due_date: number;
  overdue: number;
  /** null when the person belongs to no workspace where time can be logged. */
  logged_seconds: number | null;
  accuracy: { measured: number; accurate: number; over: number; under: number };
};

export type TModuleVerdict = "late" | "over_pace" | "nothing_delivered";

export type TCompanyModuleRow = {
  id: string;
  name: string;
  project_id: string;
  project_name: string;
  workspace_slug: string;
  is_member: boolean;
  target_date: string;
  open: number;
  verdict: TModuleVerdict;
  /** days late, days over at this pace, or the days nothing was delivered in */
  days: number;
};

export type TCompanyDashboard = {
  days: TCompanyDashboardDays;
  /** Every workspace the viewer can pick, whatever is picked now. */
  workspaces: TCompanyWorkspace[];
  excluded_workspaces: TCompanyWorkspace[];
  summary: { projects: number; open: number; delivered: number; overdue: number };
  trend: { start: string; end: string; delivered: number; created: number }[];
  /** the worst modules at risk; `total` counts all of them, `dated` and `undated` the open modules */
  modules: { items: TCompanyModuleRow[]; total: number; dated: number; undated: number };
  overdue_age: { week: number; month: number; older: number };
  planning: {
    open: number;
    without_assignee: number;
    without_due_date: number;
    estimable: number;
    without_estimate: number;
  };
  projects: TCompanyProjectRow[];
  members: TCompanyMemberRow[];
  /** false when no workspace in the report can fill the column. */
  columns: { logged_time: boolean; accuracy: boolean };
};

export class CompanyDashboardService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  /** Rejects with the response status and body, so callers can tell the refusals apart. */
  async retrieve(params: { days: TCompanyDashboardDays; workspace?: string }): Promise<TCompanyDashboard> {
    return this.get("/api/users/me/company-dashboard/", { params })
      .then((response) => response?.data as TCompanyDashboard)
      .catch((error) => {
        throw { ...error?.response?.data, status: error?.response?.status };
      });
  }
}
