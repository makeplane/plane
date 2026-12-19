/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TMindmapNode } from "@plane/types";

export const NODE_WIDTH = 220;
export const NODE_HEIGHT = 72;
export const H_GAP = 60;
export const V_GAP = 16;

type TPoint = { x: number; y: number };

const compareNodes = (a: TMindmapNode, b: TMindmapNode): number =>
  a.position - b.position || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

/**
 * Tidy-tree layout. The first root sits at x = 0; each level is one column over (right for "ltr",
 * left for "rtl"), leaves are stacked one row apart and every parent is centred on its children.
 * Nodes whose parent is missing, or that are only reachable through a cycle, become extra roots
 * stacked below. Pure and deterministic: siblings sort by `position`, then `id`.
 */
export const layoutTree = (nodes: TMindmapNode[], direction: "ltr" | "rtl"): Record<string, TPoint> => {
  const sorted = [...nodes].sort(compareNodes); // oxlint-disable-line no-array-sort -- sorts a copy;
  const ids = new Set(sorted.map((n) => n.id));
  const childrenOf = new Map<string, TMindmapNode[]>();
  for (const n of sorted) {
    if (n.parent_id === null || n.parent_id === n.id || !ids.has(n.parent_id)) continue;
    const list = childrenOf.get(n.parent_id) ?? [];
    list.push(n);
    childrenOf.set(n.parent_id, list);
  }

  const result: Record<string, TPoint> = {};
  const visited = new Set<string>();
  const columnWidth = NODE_WIDTH + H_GAP;
  const rowHeight = NODE_HEIGHT + V_GAP;
  let nextRow = 0;

  // Returns the row (may be fractional) at which `node` is placed.
  const place = (node: TMindmapNode, depth: number): number => {
    visited.add(node.id);
    const kids = (childrenOf.get(node.id) ?? []).filter((c) => !visited.has(c.id));
    let row: number;
    if (kids.length === 0) {
      row = nextRow;
      nextRow += 1;
    } else {
      const rows = kids.filter((c) => !visited.has(c.id)).map((c) => place(c, depth + 1));
      row = (rows[0] + rows[rows.length - 1]) / 2;
    }
    const x = depth * columnWidth;
    result[node.id] = { x: direction === "rtl" && x !== 0 ? -x : x, y: row * rowHeight };
    return row;
  };

  const roots = sorted.filter((n) => n.parent_id === null);
  const orphans = sorted.filter((n) => n.parent_id !== null && !ids.has(n.parent_id));
  for (const n of [...roots, ...orphans, ...sorted]) {
    if (!visited.has(n.id)) place(n, 0);
  }
  return result;
};

/** Cubic SVG path between the nearest horizontal edges of two nodes (positions are top-left corners). */
export const linkPath = (from: TPoint, to: TPoint): string => {
  const forward = to.x >= from.x;
  const startX = forward ? from.x + NODE_WIDTH : from.x;
  const endX = forward ? to.x : to.x + NODE_WIDTH;
  const startY = from.y + NODE_HEIGHT / 2;
  const endY = to.y + NODE_HEIGHT / 2;
  const mid = (startX + endX) / 2;
  return `M ${startX} ${startY} C ${mid} ${startY}, ${mid} ${endY}, ${endX} ${endY}`;
};

/**
 * Pan offset that brings the laid-out tree into view: top-left aligned for "ltr", right aligned for "rtl"
 * (the tree grows to the left of its root there, so a fixed origin would start with the children off screen).
 */
export const viewOrigin = (
  positions: Record<string, TPoint>,
  direction: "ltr" | "rtl",
  frameWidth: number,
  margin = 40
): TPoint => {
  const all = Object.values(positions);
  if (all.length === 0) return { x: margin, y: margin };
  const minY = Math.min(...all.map((p) => p.y));
  if (direction === "ltr") return { x: margin - Math.min(...all.map((p) => p.x)), y: margin - minY };
  return { x: frameWidth - margin - NODE_WIDTH - Math.max(...all.map((p) => p.x)), y: margin - minY };
};
