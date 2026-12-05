/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { clone, concat, pull, uniq } from "lodash-es";
// plane imports
import type { TIssue, TIssueGroupByOptions } from "@plane/types";

/** Group id of the column holding work items that have no value for the grouped property. */
export const NONE_GROUP_ID = "None";

/**
 * Ids added to and removed from a work item property by a drop, keyed by that property. Properties
 * saved through their own endpoint (modules, cycles) are persisted from these instead of the payload.
 */
export type IssueUpdates = {
  [groupKey: string]: {
    ADD: string[];
    REMOVE: string[];
  };
};

/** What moving a work item from one group to another changes on it. */
export type TGroupDropUpdate = {
  /** Values to write on the work item. */
  data: Partial<TIssue>;
  /** Ids added and removed, for properties that are saved through their own endpoint. */
  issueUpdates: IssueUpdates;
};

/**
 * Works out what changes when `issue` is dropped from the group `sourceGroupId` into the group
 * `destinationGroupId`. The two ids always differ; either one can be {@link NONE_GROUP_ID}.
 */
export type TGroupDropHandler = (issue: TIssue, sourceGroupId: string, destinationGroupId: string) => TGroupDropUpdate;

const toGroupValues = (groupId: string): string[] => (groupId === NONE_GROUP_ID ? [] : [groupId]);

/**
 * Builds a drop handler for a grouping whose group ids are the values of one work item property.
 * - Array properties (labels, assignees, modules) swap the source id for the destination id.
 * - Single-value properties (state, priority, cycle) take the destination id, or `null` for None.
 */
export const createIssuePropertyDropHandler =
  (property: keyof TIssue): TGroupDropHandler =>
  (issue, sourceGroupId, destinationGroupId) => {
    const currentValue: unknown = issue[property];
    let nextValue: unknown;

    if (Array.isArray(currentValue)) {
      const remainingValues = pull(clone(currentValue), sourceGroupId);
      nextValue =
        destinationGroupId === NONE_GROUP_ID ? remainingValues : uniq(concat(remainingValues, [destinationGroupId]));
    } else {
      nextValue = destinationGroupId === NONE_GROUP_ID ? null : destinationGroupId;
    }

    return {
      data: { [property]: nextValue },
      issueUpdates: {
        [property]: { ADD: toGroupValues(destinationGroupId), REMOVE: toGroupValues(sourceGroupId) },
      },
    };
  };

/**
 * Drop handlers by group-by key. A grouping supports drag and drop if and only if it has a handler
 * here, so a column a work item can be dragged into always knows what the drop writes.
 * To support another grouping, add its handler to this map; a grouping whose value is not a plain
 * work item property gets a handler of its own instead of {@link createIssuePropertyDropHandler}.
 */
export const GROUP_DROP_HANDLERS: Partial<Record<string, TGroupDropHandler>> = {
  state: createIssuePropertyDropHandler("state_id"),
  priority: createIssuePropertyDropHandler("priority"),
  assignees: createIssuePropertyDropHandler("assignee_ids"),
  labels: createIssuePropertyDropHandler("label_ids"),
  module: createIssuePropertyDropHandler("module_ids"),
  cycle: createIssuePropertyDropHandler("cycle_id"),
};

/** Whether work items can be dragged between the groups of `groupBy`. */
export const isGroupDropSupported = (groupBy: TIssueGroupByOptions | undefined): boolean =>
  !!groupBy && !!GROUP_DROP_HANDLERS[groupBy];

/** Whether work items can be dragged on a board grouped by `groupBy` and, if set, sub-grouped by `subGroupBy`. */
export const isGroupingDragSupported = (
  groupBy: TIssueGroupByOptions | undefined,
  subGroupBy: TIssueGroupByOptions | undefined
): boolean => isGroupDropSupported(groupBy) && (!subGroupBy || isGroupDropSupported(subGroupBy));

/**
 * Returns what a drop from `sourceGroupId` to `destinationGroupId` changes on `issue` for the
 * grouping `groupBy`, or `undefined` when the work item stays in its group or the grouping does
 * not support drag and drop.
 */
export const getGroupDropUpdate = (
  issue: TIssue,
  groupBy: TIssueGroupByOptions | undefined,
  sourceGroupId: string | undefined,
  destinationGroupId: string | undefined
): TGroupDropUpdate | undefined => {
  if (!groupBy || !sourceGroupId || !destinationGroupId || sourceGroupId === destinationGroupId) return undefined;

  return GROUP_DROP_HANDLERS[groupBy]?.(issue, sourceGroupId, destinationGroupId);
};
