/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type TWorkflowTrigger = "work_item.overdue" | "work_item.state_changed";

export type TWorkflowStateGroup = "backlog" | "unstarted" | "started" | "completed" | "cancelled";

export type TWorkflowPriority = "urgent" | "high" | "medium" | "low" | "none";

export type TWorkflowRecipient = "assignees" | "project_managers" | "workspace_admins";

export type TWorkflowChannel = "in_app" | "sms" | "bale";

export type TWorkflowRenewalChannel = TWorkflowChannel | "email";

export type TWorkflowCondition =
  | { type: "priority"; config: { priorities: TWorkflowPriority[] } }
  | { type: "single_duplicate"; config: Record<string, never> };

export type TWorkflowAction =
  | { type: "notify"; config: { recipients: TWorkflowRecipient[]; channels: TWorkflowChannel[] } }
  | { type: "complete_duplicate"; config: Record<string, never> };

export type TWorkflowRulePayload = {
  name: string;
  trigger: TWorkflowTrigger;
  trigger_config: {
    from_hours?: number;
    to_hours?: number | null;
    state_group?: TWorkflowStateGroup;
  };
  conditions: TWorkflowCondition[];
  actions: TWorkflowAction[];
};

export type TWorkflowRule = TWorkflowRulePayload & {
  id: string;
  /** Set only on the rules that ship with the product; those cannot be deleted. */
  code: string | null;
  is_enabled: boolean;
  enabled_at: string | null;
};

export type TWorkflowRun = {
  id: string;
  rule: string;
  rule_name: string;
  workspace_slug: string;
  issue_identifier: string;
  issue_name: string;
  status: "pending" | "success" | "failed" | "skipped";
  detail: string;
  created_at: string;
};

/** The subscription renewal reminder: one ready rule for the whole instance. */
export type TWorkflowRenewalRule = {
  days_before: number[];
  is_enabled: boolean;
  channels: TWorkflowRenewalChannel[];
  updated_at: string;
};

/** A rule as a workspace sees it: on unless the workspace switched it off. */
export type TWorkspaceWorkflowRule = {
  id: string;
  name: string;
  is_on: boolean;
};
