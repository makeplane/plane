/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TWorkflowRule } from "@plane/types";
import { canCompleteDuplicate, draftError, parseDays, toDraft, toPayload } from "./workflow-rule-form";

const rule: TWorkflowRule = {
  id: "1",
  code: null,
  is_enabled: true,
  enabled_at: "2026-12-01T00:00:00Z",
  name: "Late and urgent",
  trigger: "work_item.overdue",
  trigger_config: { from_hours: 72, to_hours: null },
  conditions: [{ type: "priority", config: { priorities: ["urgent"] } }],
  actions: [{ type: "notify", config: { recipients: ["assignees", "project_managers"], channels: ["in_app", "sms"] } }],
};

const completing = {
  ...toDraft(),
  name: "Close the twin",
  trigger: "work_item.state_changed" as const,
  stateGroup: "completed" as const,
  notify: false,
  singleDuplicate: true,
  completeDuplicate: true,
};

describe("workflow rule form", () => {
  it("starts a new rule as a day-late notice to the assignees", () => {
    expect(toPayload({ ...toDraft(), name: "  New  " })).toEqual({
      name: "New",
      trigger: "work_item.overdue",
      trigger_config: { from_hours: 24, to_hours: null },
      conditions: [],
      actions: [{ type: "notify", config: { recipients: ["assignees"], channels: ["in_app"] } }],
    });
  });

  it("gives back a stored rule unchanged", () => {
    const { id: _id, code: _code, is_enabled: _on, enabled_at: _at, ...payload } = rule;

    expect(toPayload(toDraft(rule))).toEqual(payload);
  });

  it("completes the duplicate only when the work item is completed", () => {
    expect(canCompleteDuplicate(completing)).toBe(true);
    expect(toPayload(completing)).toMatchObject({
      trigger_config: { state_group: "completed" },
      conditions: [{ type: "single_duplicate", config: {} }],
      actions: [{ type: "complete_duplicate", config: {} }],
    });

    const started = { ...completing, stateGroup: "started" as const };
    expect(canCompleteDuplicate(started)).toBe(false);
    expect(toPayload(started).actions).toEqual([]);
  });

  it.each([
    [{ name: "   " }, "rules.error.name"],
    [{ fromHours: "" }, "rules.error.hours"],
    [{ fromHours: "1.5" }, "rules.error.hours"],
    [{ fromHours: "9000" }, "rules.error.hours"],
    [{ toHours: "24" }, "rules.error.to_hours"],
    [{ notify: false }, "rules.error.action"],
    [{ recipients: [] }, "rules.error.notify"],
    [{ channels: [] }, "rules.error.notify"],
  ])("refuses %o", (change, error) => {
    expect(draftError({ ...toDraft(), name: "ok", ...change })).toBe(error);
  });

  it("accepts a complete draft", () => {
    expect(draftError({ ...toDraft(), name: "ok" })).toBeNull();
    expect(draftError(completing)).toBeNull();
  });

  it("reads reminder days written with Persian digits and commas", () => {
    expect(parseDays("۷، ۳, 1")).toEqual([7, 3, 1]);
    expect(parseDays("14 2")).toEqual([14, 2]);
    expect(parseDays("")).toBeNull();
    expect(parseDays("7, soon")).toBeNull();
    expect(parseDays("1.5")).toBeNull();
  });
});
