/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TMindmapNode } from "@plane/types";
import { H_GAP, NODE_HEIGHT, NODE_WIDTH, V_GAP, layoutTree, linkArcPath, linkPath } from "./layout";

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

describe("linkArcPath", () => {
  it("arcs over the two top-centre anchors, rising 48 above the higher one", () => {
    expect(linkArcPath({ x: 0, y: 0 }, { x: 400, y: 100 })).toBe("M 110 0 C 110 -48, 510 -48, 510 100");
  });

  it("works for a target to the left (rtl layouts)", () => {
    expect(linkArcPath({ x: 0, y: 0 }, { x: -280, y: 0 })).toBe("M 110 0 C 110 -48, -170 -48, -170 0");
  });

  it("sways sideways by 80 when both nodes share a column so the curve is not a straight line", () => {
    expect(linkArcPath({ x: 0, y: 0 }, { x: 0, y: 88 })).toBe("M 110 0 C 190 -48, 190 -48, 110 88");
  });
});
