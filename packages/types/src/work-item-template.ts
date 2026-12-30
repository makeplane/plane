/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TIssuePriorities } from "./issues";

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
