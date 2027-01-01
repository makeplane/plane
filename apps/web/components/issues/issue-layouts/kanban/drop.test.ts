/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import assert from "node:assert/strict";
import { test } from "node:test";
import { getKanbanDropDestination } from "./drop";

const cards = ["a", "b", "c"];
const todo = { groupId: "todo", columnId: "todo__high", subGroupId: "high" };
const first = { ...todo, id: "a" };
const last = { ...todo, id: "c" };
const belowMiddle = { ...todo, id: "b", canAddIssueBelow: true };

test("the lower half of a card inserts before its next sibling or appends at the end", () => {
  assert.deepEqual(getKanbanDropDestination(first, belowMiddle, cards, "sort_order"), {
    ...last,
    canAddIssueBelow: false,
  });
  const append = getKanbanDropDestination(first, { ...last, canAddIssueBelow: true }, cards, "sort_order");
  assert.ok(append);
  assert.equal(append.id, undefined);
  assert.equal(getKanbanDropDestination(last, first, cards, "sort_order")?.id, first.id);
});

test("dropping on the source, either adjacent slot or a stale target does nothing", () => {
  assert.equal(getKanbanDropDestination(first, first, cards, "sort_order"), undefined);
  assert.equal(getKanbanDropDestination(first, { ...todo, id: "b" }, cards, "sort_order"), undefined);
  assert.equal(getKanbanDropDestination(last, belowMiddle, cards, "sort_order"), undefined);
  assert.equal(getKanbanDropDestination(last, { ...todo, id: undefined }, cards, "sort_order"), undefined);
  assert.equal(getKanbanDropDestination(first, { ...todo, id: "gone" }, cards, "sort_order"), undefined);
});

test("automatic order ignores same-column drops but allows moves between swimlanes", () => {
  const otherLane = { ...todo, columnId: "todo__low", subGroupId: "low", id: undefined };
  assert.equal(getKanbanDropDestination(first, last, cards, "-created_at"), undefined);
  assert.equal(getKanbanDropDestination(first, otherLane, [], "-created_at"), otherLane);
  assert.ok(getKanbanDropDestination(first, otherLane, [], "sort_order"));
});
