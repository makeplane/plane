/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * The rule form's state, and how it becomes what the API stores. The API checks every rule
 * again; the checks here only name the mistake next to the form in the admin's language.
 */

import type {
  TWorkflowAction,
  TWorkflowChannel,
  TWorkflowCondition,
  TWorkflowPriority,
  TWorkflowRecipient,
  TWorkflowRule,
  TWorkflowRulePayload,
  TWorkflowStateGroup,
  TWorkflowTrigger,
} from "@plane/types";

export const WORKFLOW_TRIGGERS: TWorkflowTrigger[] = ["work_item.overdue", "work_item.state_changed"];
export const WORKFLOW_STATE_GROUPS: TWorkflowStateGroup[] = [
  "backlog",
  "unstarted",
  "started",
  "completed",
  "cancelled",
];
export const WORKFLOW_PRIORITIES: TWorkflowPriority[] = ["urgent", "high", "medium", "low", "none"];
export const WORKFLOW_RECIPIENTS: TWorkflowRecipient[] = ["assignees", "project_managers", "workspace_admins"];
export const WORKFLOW_CHANNELS: TWorkflowChannel[] = ["in_app", "sms", "bale"];
export const WORKFLOW_MAX_HOURS = 8760;

export type TRuleDraft = {
  name: string;
  trigger: TWorkflowTrigger;
  fromHours: string;
  toHours: string;
  stateGroup: TWorkflowStateGroup;
  priorities: TWorkflowPriority[];
  singleDuplicate: boolean;
  notify: boolean;
  recipients: TWorkflowRecipient[];
  channels: TWorkflowChannel[];
  completeDuplicate: boolean;
};

export type TRuleDraftError =
  | "rules.error.name"
  | "rules.error.hours"
  | "rules.error.to_hours"
  | "rules.error.action"
  | "rules.error.notify";

export function toDraft(rule?: TWorkflowRule): TRuleDraft {
  const notify = rule?.actions.find((action) => action.type === "notify");
  const priority = rule?.conditions.find((condition) => condition.type === "priority");
  return {
    name: rule?.name ?? "",
    trigger: rule?.trigger ?? "work_item.overdue",
    fromHours: String(rule?.trigger_config.from_hours ?? 24),
    toHours: rule?.trigger_config.to_hours ? String(rule.trigger_config.to_hours) : "",
    stateGroup: rule?.trigger_config.state_group ?? "completed",
    priorities: priority?.config.priorities ?? [],
    singleDuplicate: !!rule?.conditions.some((condition) => condition.type === "single_duplicate"),
    notify: rule ? !!notify : true,
    recipients: notify?.config.recipients ?? ["assignees"],
    channels: notify?.config.channels ?? ["in_app"],
    completeDuplicate: !!rule?.actions.some((action) => action.type === "complete_duplicate"),
  };
}

export function canCompleteDuplicate(draft: TRuleDraft): boolean {
  return draft.trigger === "work_item.state_changed" && draft.stateGroup === "completed";
}

export function toPayload(draft: TRuleDraft): TWorkflowRulePayload {
  const conditions: TWorkflowCondition[] = [];
  if (draft.priorities.length) conditions.push({ type: "priority", config: { priorities: draft.priorities } });
  if (draft.singleDuplicate) conditions.push({ type: "single_duplicate", config: {} });

  const actions: TWorkflowAction[] = [];
  if (draft.notify)
    actions.push({ type: "notify", config: { recipients: draft.recipients, channels: draft.channels } });
  if (draft.completeDuplicate && canCompleteDuplicate(draft)) actions.push({ type: "complete_duplicate", config: {} });

  return {
    name: draft.name.trim(),
    trigger: draft.trigger,
    trigger_config:
      draft.trigger === "work_item.overdue"
        ? { from_hours: Number(draft.fromHours), to_hours: draft.toHours.trim() ? Number(draft.toHours) : null }
        : { state_group: draft.stateGroup },
    conditions,
    actions,
  };
}

const isHours = (value: string) => {
  const hours = Number(value);
  return Number.isInteger(hours) && hours >= 1 && hours <= WORKFLOW_MAX_HOURS;
};

export function draftError(draft: TRuleDraft): TRuleDraftError | null {
  if (!draft.name.trim()) return "rules.error.name";
  if (draft.trigger === "work_item.overdue") {
    if (!isHours(draft.fromHours)) return "rules.error.hours";
    if (draft.toHours.trim() && (!isHours(draft.toHours) || Number(draft.toHours) <= Number(draft.fromHours)))
      return "rules.error.to_hours";
  }
  if (toPayload(draft).actions.length === 0) return "rules.error.action";
  if (draft.notify && (!draft.recipients.length || !draft.channels.length)) return "rules.error.notify";
  return null;
}

const PERSIAN_AND_ARABIC_DIGITS = /[۰-۹٠-٩]/g;

/** "۷، ۳، ۱" → [7, 3, 1]; null when a part is not a whole number. The API checks the range. */
export function parseDays(text: string): number[] | null {
  const western = text.replace(PERSIAN_AND_ARABIC_DIGITS, (digit) => String(digit.charCodeAt(0) & 0xf));
  const parts = western.split(/[,،\s]+/).filter(Boolean);
  if (!parts.length || !parts.every((part) => /^\d+$/.test(part))) return null;
  return parts.map(Number);
}
