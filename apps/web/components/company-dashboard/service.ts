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

export type TCompanyCostCurrency = {
  currency: string;
  /** null when no work item of the currency has a cost value */
  budget: number | null;
  actual: number;
  unpriced_seconds: number;
};

export type TCompanyCostProject = {
  id: string;
  name: string;
  workspace_slug: string;
  currency: string;
  budget: number | null;
  actual: number;
  /** null without a budget, or while some of the time has no rate */
  used_percent: number | null;
  unpriced_seconds: number;
  unvalued_items: number;
};

export type TCompanyCostTrend = { start: string; end: string; currency: string; actual: number | null };

export type TCompanyCost = {
  currencies: TCompanyCostCurrency[];
  projects: TCompanyCostProject[];
  trend: TCompanyCostTrend[];
  /** projects whose cost the viewer may not read, left out of the tab */
  hidden_projects: number;
};

export type TCompanyMemberRow = {
  id: string;
  display_name: string;
  avatar_url: string;
  delivered: number;
  on_time: number;
  with_due_date: number;
  /** open work items the person is assigned to */
  open: number;
  /** the sum of the person's allocated shares of their projects; null when none is set */
  allocated_percent: number | null;
  capacity_hours: number | null;
  utilization_percent: number | null;
  /** null when the viewer may not read this person's rates */
  cost: { currency: string; amount: number | null }[] | null;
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
  /** null when the cost tab is not in the plan of any covered workspace */
  cost: TCompanyCost | null;
  /** false when no workspace in the report can fill the column. */
  columns: { logged_time: boolean; accuracy: boolean; cost: boolean; capacity: boolean };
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
