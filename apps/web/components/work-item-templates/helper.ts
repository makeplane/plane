/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { v4 as uuidv4 } from "uuid";
// plane imports
import type { TWorkItemTemplate, TWorkItemTemplatePayload, TWorkItemTemplateStep } from "@plane/types";

/** The limits of the API. */
export const MAX_STEPS = 50;
export const MAX_DAYS = 2600;
export const NEW_TEMPLATE_ID = "new";

export const templatesKey = (workspaceSlug: string) => `WORK_ITEM_TEMPLATES_${workspaceSlug}`;
export const templateKey = (workspaceSlug: string, id: string) => `WORK_ITEM_TEMPLATE_${workspaceSlug}_${id}`;

/** A step in the editor. The days are empty while a number is being typed; the key lives in the browser only. */
export type TStepDraft = Omit<TWorkItemTemplateStep, "id" | "start_offset_days" | "duration_days"> & {
  key: string;
  start_offset_days: number | null;
  duration_days: number | null;
};

export type TTemplateDraft = Pick<
  TWorkItemTemplate,
  "name" | "description" | "default_project_id" | "link_sequence" | "is_active"
> & { steps: TStepDraft[] };

/** The first working day after the step, where the next one starts by default. */
export const stepEnd = (step: TStepDraft) => (step.start_offset_days ?? 0) + Math.max(step.duration_days ?? 1, 1);

export const totalDays = (steps: TStepDraft[]) => Math.max(0, ...steps.map(stepEnd));

export const newStep = (previous?: TStepDraft): TStepDraft => ({
  key: uuidv4(),
  name: "",
  description_html: "<p></p>",
  assignee_id: null,
  priority: "none",
  start_offset_days: previous ? Math.min(stepEnd(previous), MAX_DAYS) : 0,
  duration_days: 1,
});

export const toDraft = (template?: TWorkItemTemplate): TTemplateDraft => ({
  name: template?.name ?? "",
  description: template?.description ?? "",
  default_project_id: template?.default_project_id ?? null,
  link_sequence: template?.link_sequence ?? false,
  is_active: template?.is_active ?? true,
  steps: template
    ? template.steps.map((step) => ({
        key: step.id,
        name: step.name,
        description_html: step.description_html,
        assignee_id: step.assignee_id,
        priority: step.priority,
        start_offset_days: step.start_offset_days,
        duration_days: step.duration_days,
      }))
    : [newStep()],
});

export const toPayload = (draft: TTemplateDraft): TWorkItemTemplatePayload => ({
  ...draft,
  name: draft.name.trim(),
  description: draft.description.trim(),
  steps: draft.steps.map(({ key: _key, ...step }) => ({
    ...step,
    name: step.name.trim(),
    start_offset_days: step.start_offset_days ?? 0,
    duration_days: step.duration_days ?? 1,
  })),
});

const isWithin = (value: number | null, min: number) => value !== null && value >= min;

/** Translation key of the first thing that keeps the draft from being saved. */
export const getDraftErrorKey = (draft: TTemplateDraft): string | undefined => {
  if (!draft.name.trim()) return "work_item_template.errors.name";
  if (!draft.steps.length) return "work_item_template.errors.no_steps";
  if (draft.steps.some((step) => !step.name.trim())) return "work_item_template.errors.step_name";
  if (draft.steps.some((step) => !isWithin(step.start_offset_days, 0) || !isWithin(step.duration_days, 1)))
    return "work_item_template.errors.step_days";
  return undefined;
};

/** Moves an item to stand at `to`, an index in the list as it was before the move. */
export const moveStep = (steps: TStepDraft[], from: number, to: number): TStepDraft[] => {
  const result = [...steps];
  const [moved] = result.splice(from, 1);
  if (!moved) return steps;
  result.splice(to > from ? to - 1 : to, 0, moved);
  return result;
};

/** Translation key for a rejected change. The API answers in English. */
export const getTemplateErrorKey = (error: unknown): string => {
  const text = JSON.stringify(error ?? "");
  if (text.includes("NAME_ALREADY_EXISTS")) return "team_structure.errors.name_taken";
  if (text.includes("Assignees must be")) return "work_item_template.errors.assignee";
  if (text.includes("Project is not valid")) return "work_item_template.errors.project";
  if (text.includes("Only the author")) return "work_item_template.read_only";
  return "something_went_wrong_please_try_again";
};

export const productTasksKey = (workspaceSlug: string, productId: string) =>
  `PRODUCT_TEMPLATE_TASKS_${workspaceSlug}_${productId}`;

/** Translation key for a refused application. */
export const getApplyErrorKey = (error: unknown): string => {
  const text = JSON.stringify(error ?? "");
  if (text.includes("TEMPLATE_NOT_FOUND")) return "work_item_template.apply.errors.template";
  if (text.includes("PROJECT_NOT_FOUND") || text.includes("PROJECT_NOT_WRITABLE"))
    return "work_item_template.apply.errors.project";
  if (text.includes("not a member of the project")) return "work_item_template.apply.errors.assignee";
  return "something_went_wrong_please_try_again";
};
