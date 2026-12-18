/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type TPortfolioState = "draft" | "planned" | "active" | "completed" | "closed";
export type TProjectPlanningState = "draft" | "planning" | "execution" | "monitoring" | "completed" | "cancelled";
export type TProjectPriority = "urgent" | "high" | "medium" | "low" | "none";
export type TProjectHealth = "on_track" | "at_risk" | "off_track";
export type TPortfolioUser = { id: string; display_name: string; avatar_url: string | null };
export type TProjectHealthUpdate = {
  id: string;
  project_id: string;
  health: TProjectHealth;
  description: string;
  completed_issues: number;
  total_issues: number;
  created_at: string;
  updated_at: string;
  created_by: TPortfolioUser | null;
};
// a Plane module with a target date
export type TPortfolioMilestone = {
  id: string;
  name: string;
  status: string;
  start_date: string | null;
  target_date: string | null;
  total_issues: number;
  completed_issues: number;
  percent: number;
};
export type TPortfolioProject = {
  id: string;
  name: string;
  identifier: string;
  logo_props: any;
  network: number;
  archived_at: string | null;
  project_lead: TPortfolioUser | null;
  member_count: number;
  my_role: number | null;
  planning: {
    state: TProjectPlanningState;
    priority: TProjectPriority;
    start_date: string | null;
    target_date: string | null;
  };
  progress: {
    backlog: number;
    unstarted: number;
    started: number;
    completed: number;
    cancelled: number;
    total: number;
    percent: number;
    overdue: number;
  };
  milestones: TPortfolioMilestone[];
  active_cycle: { id: string; name: string; end_date: string | null } | null;
  latest_update: TProjectHealthUpdate | null;
  health: TProjectHealth | null;
  is_overdue: boolean;
  last_activity_at: string | null;
};
export type TPortfolioSummary = {
  total_projects: number;
  hidden_project_count: number;
  completed_projects: number;
  in_progress_projects: number;
  at_risk_projects: number;
  overdue_projects: number;
  state_distribution: Record<TProjectPlanningState, number>;
  health_distribution: Record<TProjectHealth | "none", number>;
  total_issues: number;
  completed_issues: number;
  percent: number;
};
export type TPortfolio = {
  id: string;
  name: string;
  description: string;
  logo_props: any;
  lead: TPortfolioUser | null;
  state: TPortfolioState;
  start_date: string | null;
  target_date: string | null;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
  created_by: TPortfolioUser | null;
  project_ids: string[];
  summary: TPortfolioSummary;
  projects?: TPortfolioProject[];
};
export type TPortfolioProjectDetail = TPortfolioProject & {
  members: (TPortfolioUser & { role: number })[];
  cycles: { id: string; name: string; start_date: string | null; end_date: string | null }[];
  activity: {
    id: string;
    verb: string;
    field: string | null;
    new_value: string | null;
    created_at: string;
    actor: TPortfolioUser | null;
    issue: { id: string; sequence_id: number; name: string } | null;
  }[];
  updates: TProjectHealthUpdate[];
};

export type TPortfolioPayload = {
  name?: string;
  description?: string;
  state?: TPortfolioState;
  lead_id?: string | null;
  start_date?: string | null;
  target_date?: string | null;
  logo_props?: any;
  archived?: boolean;
};

export type TProjectPlanningPayload = {
  state?: TProjectPlanningState;
  priority?: TProjectPriority;
  start_date?: string | null;
  target_date?: string | null;
};

// props shared by the tabs / panel that pf-web-b fills in
export type TPortfolioTabProps = { portfolio: TPortfolio; onOpenProject: (projectId: string) => void };
