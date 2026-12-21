/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Attrs, NodeType } from "@tiptap/pm/model";

// keep in sync with MAX_CELL_SPAN in apps/api/plane/utils/content_validator.py
const MAX_CELL_SPAN = 100;

const getCellSpan = (value: unknown): number => {
  const span = Math.trunc(Number(value));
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
