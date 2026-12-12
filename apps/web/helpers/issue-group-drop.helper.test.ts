/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TIssue, TIssueGroupByOptions } from "@plane/types";
import {
  createIssuePropertyDropHandler,
  getGroupDropUpdate,
  isGroupDropSupported,
  isGroupingDragSupported,
  NONE_GROUP_ID,
} from "./issue-group-drop.helper";

const buildIssue = (overrides: Partial<TIssue> = {}): TIssue =>
  ({
    id: "issue-1",
    project_id: "project-1",
    state_id: "state-todo",
    priority: "medium",
    assignee_ids: ["user-1", "user-2"],
    label_ids: ["label-1"],
    module_ids: ["module-1"],
    cycle_id: "cycle-1",
    ...overrides,
  }) as TIssue;

describe("createIssuePropertyDropHandler", () => {
  describe("single-value property", () => {
    const dropOnState = createIssuePropertyDropHandler("state_id");

    it("writes the destination group id", () => {
      expect(dropOnState(buildIssue(), "state-todo", "state-done")).toEqual({
        data: { state_id: "state-done" },
        issueUpdates: { state_id: { ADD: ["state-done"], REMOVE: ["state-todo"] } },
      });
    });

    it("clears the value when dropped on the None group", () => {
      const update = dropOnState(buildIssue(), "state-todo", NONE_GROUP_ID);

      expect(update.data).toEqual({ state_id: null });
      expect(update.issueUpdates.state_id).toEqual({ ADD: [], REMOVE: ["state-todo"] });
    });

    it("sets the value when dragged out of the None group", () => {
      const update = dropOnState(buildIssue({ state_id: null as unknown as string }), NONE_GROUP_ID, "state-done");

      expect(update.data).toEqual({ state_id: "state-done" });
      expect(update.issueUpdates.state_id).toEqual({ ADD: ["state-done"], REMOVE: [] });
    });
  });

  describe("array property", () => {
    const dropOnAssignees = createIssuePropertyDropHandler("assignee_ids");

    it("swaps the source id for the destination id and keeps the other values", () => {
      expect(dropOnAssignees(buildIssue(), "user-1", "user-3")).toEqual({
        data: { assignee_ids: ["user-2", "user-3"] },
        issueUpdates: { assignee_ids: { ADD: ["user-3"], REMOVE: ["user-1"] } },
      });
    });

    it("does not duplicate a destination id the work item already has", () => {
      const update = dropOnAssignees(buildIssue(), "user-1", "user-2");

      expect(update.data).toEqual({ assignee_ids: ["user-2"] });
    });

    it("only removes the source id when dropped on the None group", () => {
      const update = dropOnAssignees(buildIssue(), "user-1", NONE_GROUP_ID);

      expect(update.data).toEqual({ assignee_ids: ["user-2"] });
      expect(update.issueUpdates.assignee_ids).toEqual({ ADD: [], REMOVE: ["user-1"] });
    });

    it("only adds the destination id when dragged out of the None group", () => {
      const update = dropOnAssignees(buildIssue({ assignee_ids: [] }), NONE_GROUP_ID, "user-3");

      expect(update.data).toEqual({ assignee_ids: ["user-3"] });
      expect(update.issueUpdates.assignee_ids).toEqual({ ADD: ["user-3"], REMOVE: [] });
    });

    it("does not mutate the work item", () => {
      const issue = buildIssue();

      dropOnAssignees(issue, "user-1", "user-3");

      expect(issue.assignee_ids).toEqual(["user-1", "user-2"]);
    });
  });
});

describe("getGroupDropUpdate", () => {
  it.each<[NonNullable<TIssueGroupByOptions>, string, string, string, Partial<TIssue>]>([
    ["state", "state_id", "state-todo", "state-done", { state_id: "state-done" }],
    ["priority", "priority", "medium", "urgent", { priority: "urgent" }],
    ["assignees", "assignee_ids", "user-1", "user-3", { assignee_ids: ["user-2", "user-3"] }],
    ["labels", "label_ids", "label-1", "label-2", { label_ids: ["label-2"] }],
    ["module", "module_ids", "module-1", "module-2", { module_ids: ["module-2"] }],
    ["cycle", "cycle_id", "cycle-1", "cycle-2", { cycle_id: "cycle-2" }],
  ])("grouped by %s, writes %s", (groupBy, property, sourceGroupId, destinationGroupId, expectedData) => {
    const update = getGroupDropUpdate(buildIssue(), groupBy, sourceGroupId, destinationGroupId);

    expect(update?.data).toEqual(expectedData);
    expect(update?.issueUpdates).toEqual({ [property]: { ADD: [destinationGroupId], REMOVE: [sourceGroupId] } });
  });

  it("returns nothing when the work item stays in its group", () => {
    expect(getGroupDropUpdate(buildIssue(), "state", "state-todo", "state-todo")).toBeUndefined();
  });

  it("returns nothing when there is no grouping", () => {
    expect(getGroupDropUpdate(buildIssue(), undefined, "state-todo", "state-done")).toBeUndefined();
    expect(getGroupDropUpdate(buildIssue(), null, "state-todo", "state-done")).toBeUndefined();
  });

  it("returns nothing when a group id is missing", () => {
    expect(getGroupDropUpdate(buildIssue(), "state", undefined, "state-done")).toBeUndefined();
    expect(getGroupDropUpdate(buildIssue(), "state", "state-todo", undefined)).toBeUndefined();
  });

  it("returns nothing for a grouping that does not support drag and drop", () => {
    expect(getGroupDropUpdate(buildIssue(), "created_by", "user-1", "user-2")).toBeUndefined();
  });
});

describe("isGroupDropSupported", () => {
  it.each<TIssueGroupByOptions>(["state", "priority", "assignees", "labels", "module", "cycle"])(
    "supports %s",
    (groupBy) => {
      expect(isGroupDropSupported(groupBy)).toBe(true);
    }
  );

  it.each<TIssueGroupByOptions | undefined>([
    "state_detail.group",
    "project",
    "team_project",
    "created_by",
    "target_date",
    null,
    undefined,
  ])("does not support %s", (groupBy) => {
    expect(isGroupDropSupported(groupBy)).toBe(false);
  });
});

describe("isGroupingDragSupported", () => {
  it("supports a supported grouping without a sub-grouping", () => {
    expect(isGroupingDragSupported("state", undefined)).toBe(true);
    expect(isGroupingDragSupported("state", null)).toBe(true);
  });

  it("supports a supported grouping with a supported sub-grouping", () => {
    expect(isGroupingDragSupported("state", "priority")).toBe(true);
  });

  it("does not support an unsupported sub-grouping", () => {
    expect(isGroupingDragSupported("state", "created_by")).toBe(false);
  });

  it("does not support an unsupported or missing grouping", () => {
    expect(isGroupingDragSupported("created_by", undefined)).toBe(false);
    expect(isGroupingDragSupported(undefined, "state")).toBe(false);
  });
});
