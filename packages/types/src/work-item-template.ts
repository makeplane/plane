/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TIssuePriorities } from "./issues";
import type { TStateGroups } from "./state";

/** A future task. Its start and length are in working days, counted from the day the template is applied from. */
export type TWorkItemTemplateStep = {
  id: string;
  name: string;
  description_html: string;
  assignee_id: string | null;
  priority: TIssuePriorities;
  start_offset_days: number;
  duration_days: number;
};

/** A standard sequence of tasks that is applied to a product to create them at once. */
export type TWorkItemTemplate = {
  id: string;
  name: string;
  description: string;
  default_project_id: string | null;
  link_sequence: boolean;
  is_active: boolean;
  sort_order: number;
  steps: TWorkItemTemplateStep[];
  /** Working days from the start date to the end of the last step. */
  total_days: number;
  /** The author and workspace admins. */
  can_edit: boolean;
  created_by: string | null;
  created_at: string;
  updated_at: string;
};

/** Steps are sent and replaced as a whole. */
export type TWorkItemTemplatePayload = Partial<
  Pick<TWorkItemTemplate, "name" | "description" | "default_project_id" | "link_sequence" | "is_active">
> & { steps?: Omit<TWorkItemTemplateStep, "id">[] };

/** Changes to one step for a single application; the template keeps its own values. */
export type TWorkItemTemplateStepChange = {
  index: number;
  assignee_id?: string | null;
  start_date?: string;
  target_date?: string;
};

export type TWorkItemTemplateApplyPayload = {
  template_id: string;
  target_project_id: string;
  start_date: string;
  steps: TWorkItemTemplateStepChange[];
};

export type TWorkItemTemplatePlanItem = {
  index: number;
  name: string;
  description_html: string;
  priority: TIssuePriorities;
  assignee_id: string | null;
  start_date: string;
  target_date: string;
  warnings: (
    | { code: "ASSIGNEE_NOT_PROJECT_MEMBER"; assignee_id: string }
    | { code: "AFTER_PRODUCT_END"; product_target_date: string }
  )[];
};

/** The tasks a template would create, as the server counts them. */
export type TWorkItemTemplatePlan = {
  template_id: string;
  project_id: string;
  /** The day the steps are counted from: a weekend moves to Monday. */
  start_date: string;
  items: TWorkItemTemplatePlanItem[];
  warnings: ({ code: "PRODUCT_CLOSED" } | { code: "ALREADY_APPLIED"; applied_at: string; applied_by: string | null })[];
};

export type TWorkItemTemplateApplied = {
  application_id: string;
  project_id: string;
  issues: { id: string; name: string; sequence_id: number; start_date: string; target_date: string }[];
};

/** A task that a template created for a product. */
export type TProductTemplateTask = {
  id: string;
  name: string;
  sequence_id: number;
  project_id: string;
  project_identifier: string;
  project_name: string;
  state: { id: string; name: string; group: TStateGroups; color: string } | null;
  assignee_ids: string[];
  start_date: string | null;
  target_date: string | null;
  application_id: string;
  template_name: string;
  same_project: boolean;
};
