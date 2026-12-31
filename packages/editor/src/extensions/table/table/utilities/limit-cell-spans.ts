/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Attrs, NodeType } from "@tiptap/pm/model";
import type { EditorState } from "@tiptap/pm/state";
import { isInTable, selectedRect } from "@tiptap/pm/tables";

// keep MAX_CELL_SPAN and the way a span is read in sync with apps/api/plane/utils/content_validator.py
const MAX_CELL_SPAN = 100;
const CELL_SPAN_PATTERN = /^[ \t\n\f\r]*([+-]?[0-9]+)/;

const getCellSpan = (value: unknown): number => {
  // like a browser, read the whole number that a text starts with
  const span = Math.trunc(Number(typeof value === "number" ? value : CELL_SPAN_PATTERN.exec(String(value))?.[1]));
  return span >= 1 ? Math.min(span, MAX_CELL_SPAN) : 1;
};

/**
 * Keeps the spans of every cell created with this node type between 1 and MAX_CELL_SPAN.
 *
 * ProseMirror computes the attributes of every new node here, including cells loaded from JSON or Yjs, which
 * skip the attribute's `parseHTML`. A `validate` on the attribute would throw instead, and the Yjs binding
 * deletes a cell it cannot create from the shared document.
 */
export const limitCellSpans = (type: NodeType) => {
  // `computeAttrs` is missing from the published types
  const cellType = type as NodeType & { computeAttrs: (attrs: Attrs | null) => Attrs };
  const computeAttrs = cellType.computeAttrs.bind(cellType);
  cellType.computeAttrs = (attrs) => {
    const computed = computeAttrs(attrs);
    return { ...computed, colspan: getCellSpan(computed.colspan), rowspan: getCellSpan(computed.rowspan) };
  };
};

/**
 * Returns false if adding a column or row on this side of the selection would widen a cell past MAX_CELL_SPAN.
 * The cell would keep its span, and its row would end up shorter than the others.
 */
export const canAddBeside = (state: EditorState, side: "left" | "right" | "top" | "bottom"): boolean => {
  if (!isInTable(state)) return false;
  const { map, table, [side]: index } = selectedRect(state);
  if (index === 0) return true;
  const isColumn = side === "left" || side === "right";
  return !map.map.some(
    (pos, i) =>
      (isColumn ? i % map.width : Math.floor(i / map.width)) === index &&
      map.map[i - (isColumn ? 1 : map.width)] === pos &&
      table.nodeAt(pos)?.attrs[isColumn ? "colspan" : "rowspan"] >= MAX_CELL_SPAN
  );
};

/** Returns false if the merged cell would span more than MAX_CELL_SPAN columns or rows. */
export const canMergeSelection = (state: EditorState): boolean => {
  if (!isInTable(state)) return false;
  const { left, right, top, bottom } = selectedRect(state);
  return right - left <= MAX_CELL_SPAN && bottom - top <= MAX_CELL_SPAN;
};
