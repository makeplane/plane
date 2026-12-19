/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TMindmapNode } from "@plane/types";
import { H_GAP, NODE_HEIGHT, NODE_WIDTH, V_GAP, layoutTree, linkPath, viewOrigin } from "./layout";

const node = (id: string, parent_id: string | null, position = 0): TMindmapNode => ({
  id,
  parent_id,
  text: id,
  position,
  module_id: null,
  module_unavailable: false,
});

const COL = NODE_WIDTH + H_GAP;
const ROW = NODE_HEIGHT + V_GAP;

describe("layoutTree", () => {
  it("places a single root at the origin", () => {
    expect(layoutTree([node("r", null)], "ltr")).toEqual({ r: { x: 0, y: 0 } });
  });

  it("orders children by position and centres the parent", () => {
    const pos = layoutTree([node("r", null), node("b", "r", 2), node("a", "r", 1)], "ltr");
    expect(pos.a).toEqual({ x: COL, y: 0 });
    expect(pos.b).toEqual({ x: COL, y: ROW });
    expect(pos.r).toEqual({ x: 0, y: ROW / 2 });
  });

  it("breaks position ties by id and ignores input order", () => {
    const nodes = [node("r", null), node("b", "r", 1), node("a", "r", 1)];
    const one = layoutTree(nodes, "ltr");
    const reversed = [...nodes];
    reversed.reverse();
    const two = layoutTree(reversed, "ltr");
    expect(one).toEqual(two);
    expect(one.a.y).toBeLessThan(one.b.y);
  });

  it("mirrors x for rtl", () => {
    const nodes = [node("r", null), node("a", "r", 1), node("g", "a", 1)];
    const ltr = layoutTree(nodes, "ltr");
    const rtl = layoutTree(nodes, "rtl");
    expect(rtl.r.x).toBe(0);
    expect(rtl.a).toEqual({ x: -COL, y: ltr.a.y });
    expect(rtl.g).toEqual({ x: -2 * COL, y: ltr.g.y });
  });

  it("lays an orphan out as an extra root below", () => {
    const pos = layoutTree([node("r", null), node("o", "missing")], "ltr");
    expect(pos.o.x).toBe(0);
    expect(pos.o.y).toBe(ROW);
  });

  it("terminates on a cycle and places every node", () => {
    const pos = layoutTree([node("a", "b"), node("b", "a")], "ltr");
    const keys = Object.keys(pos);
    keys.sort();
    expect(keys).toEqual(["a", "b"]);
  });

  it("returns an empty map for no nodes", () => {
    expect(layoutTree([], "ltr")).toEqual({});
  });
});

describe("linkPath", () => {
  it("runs from the right edge to the left edge when the target is to the right", () => {
    const d = linkPath({ x: 0, y: 0 }, { x: COL, y: 0 });
    expect(d.startsWith(`M ${NODE_WIDTH} ${NODE_HEIGHT / 2}`)).toBe(true);
    expect(d.endsWith(`${COL} ${NODE_HEIGHT / 2}`)).toBe(true);
    expect(d).toContain("C");
  });

  it("runs from the left edge to the right edge when the target is to the left", () => {
    const d = linkPath({ x: 0, y: 0 }, { x: -COL, y: 0 });
    expect(d.startsWith(`M 0 ${NODE_HEIGHT / 2}`)).toBe(true);
    expect(d.endsWith(`${-COL + NODE_WIDTH} ${NODE_HEIGHT / 2}`)).toBe(true);
  });
});

describe("viewOrigin", () => {
  const nodes = [node("r", null), node("a", "r", 1), node("g", "a", 1)];

  it("ltr: the root sits at the margin", () => {
    expect(viewOrigin(layoutTree(nodes, "ltr"), "ltr", 1200)).toEqual({ x: 40, y: 40 });
  });

  it("rtl: the root is right aligned so the children to its left are on screen", () => {
    const positions = layoutTree(nodes, "rtl");
    const origin = viewOrigin(positions, "rtl", 1200);
    expect(origin.x).toBe(1200 - 40 - NODE_WIDTH);
    for (const p of Object.values(positions)) {
      expect(p.x + origin.x).toBeGreaterThanOrEqual(0);
      expect(p.x + origin.x + NODE_WIDTH).toBeLessThanOrEqual(1200 - 40);
    }
    expect(positions.a.x + origin.x).toBeGreaterThan(0);
  });

  it("an empty map keeps the default margin", () => {
    expect(viewOrigin({}, "rtl", 1200)).toEqual({ x: 40, y: 40 });
  });
});
