/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TMindmapNode } from "@plane/types";
import { NODE_HEIGHT, NODE_WIDTH, layoutTree } from "./layout";
import { routeLink, routeWaypoints } from "./link-route";
import type { Rect } from "./link-route";

const W = 220;
const H = 72;
const rect = (x: number, y: number, width = W, height = H): Rect => ({ x, y, width, height });
const PAD = 8;

type P = { x: number; y: number };

/** Length of an axis-aligned polyline lying strictly inside `r` grown by `pad`. */
const overlapLength = (all: P[], r: Rect, pad = PAD): number => {
  const pts = all.length > 3 ? all.slice(1, -1) : all;
  const x0 = r.x - pad;
  const x1 = r.x + r.width + pad;
  const y0 = r.y - pad;
  const y1 = r.y + r.height + pad;
  let total = 0;
  for (let i = 1; i < pts.length; i++) {
    const a = pts[i - 1];
    const b = pts[i];
    const steps = Math.max(1, Math.ceil(Math.hypot(b.x - a.x, b.y - a.y)));
    for (let k = 0; k < steps; k++) {
      const t = (k + 0.5) / steps;
      const x = a.x + (b.x - a.x) * t;
      const y = a.y + (b.y - a.y) * t;
      if (x > x0 && x < x1 && y > y0 && y < y1) total += Math.hypot(b.x - a.x, b.y - a.y) / steps;
    }
  }
  return total;
};

const pathLength = (pts: P[]) =>
  pts.reduce((s, p, i) => (i ? s + Math.hypot(p.x - pts[i - 1].x, p.y - pts[i - 1].y) : 0), 0);

/** Parses "M x y L x y Q cx cy x y ..." into flattened points (quadratics sampled). */
const flatten = (d: string): P[] => {
  const tokens = d.split(/\s+/);
  const pts: P[] = [];
  let i = 0;
  while (i < tokens.length) {
    const c = tokens[i++];
    if (c === "M" || c === "L") pts.push({ x: Number(tokens[i++]), y: Number(tokens[i++]) });
    else if (c === "Q") {
      const cx = Number(tokens[i++]);
      const cy = Number(tokens[i++]);
      const ex = Number(tokens[i++]);
      const ey = Number(tokens[i++]);
      const s = pts[pts.length - 1];
      for (let k = 1; k <= 40; k++) {
        const t = k / 40;
        pts.push({
          x: (1 - t) * (1 - t) * s.x + 2 * (1 - t) * t * cx + t * t * ex,
          y: (1 - t) * (1 - t) * s.y + 2 * (1 - t) * t * cy + t * t * ey,
        });
      }
    }
  }
  return pts;
};

const distToPolyline = (p: P, pts: P[]) => {
  let best = Infinity;
  for (let i = 1; i < pts.length; i++) {
    const a = pts[i - 1];
    const b = pts[i];
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const len2 = dx * dx + dy * dy;
    const t = len2 === 0 ? 0 : Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2));
    best = Math.min(best, Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy)));
  }
  return best;
};

describe("routeWaypoints", () => {
  it("free case: leaves the source top-centre going up and enters the target top-centre going down", () => {
    const from = rect(0, 0);
    const to = rect(280, 0);
    const pts = routeWaypoints(from, to, [from, to]);
    expect(pts).toEqual([
      { x: 110, y: 0 },
      { x: 110, y: -20 },
      { x: 390, y: -20 },
      { x: 390, y: 0 },
    ]);
  });

  it("detours around an obstacle sitting directly between the nodes", () => {
    const from = rect(0, 0);
    const to = rect(560, 0);
    const mid = rect(280, -40, 220, 150);
    const pts = routeWaypoints(from, to, [from, mid, to]);
    expect(pts[0]).toEqual({ x: 110, y: 0 });
    expect(pts[1]).toEqual({ x: 110, y: expect.any(Number) });
    expect(pts[1].y).toBeLessThan(0);
    expect(pts[pts.length - 1]).toEqual({ x: 670, y: 0 });
    expect(pts[pts.length - 2].x).toBe(670);
    expect(pts[pts.length - 2].y).toBeLessThan(0);
    expect(overlapLength(pts, mid)).toBe(0);
    expect(overlapLength(pts, from)).toBe(0);
    expect(overlapLength(pts, to)).toBe(0);
  });

  it("every segment is axis-aligned", () => {
    const from = rect(0, 0);
    const to = rect(560, 200);
    const pts = routeWaypoints(from, to, [from, to, rect(280, -40, 220, 150)]);
    for (let i = 1; i < pts.length; i++) expect(pts[i].x === pts[i - 1].x || pts[i].y === pts[i - 1].y).toBe(true);
  });

  it("with no free route (target walled in) still returns a path and crosses less than the direct line", () => {
    const from = rect(0, 0);
    const to = rect(800, 0);
    const ring = [rect(740, -60, 340, 40), rect(740, -60, 40, 200), rect(1040, -60, 40, 200), rect(740, 100, 340, 40)];
    const pts = routeWaypoints(from, to, [from, to, ...ring]);
    expect(pts[0]).toEqual({ x: 110, y: 0 });
    expect(pts[pts.length - 1]).toEqual({ x: 910, y: 0 });
    const routed = ring.reduce((s, r) => s + overlapLength(pts, r), 0);
    const direct = [
      { x: 110, y: 0 },
      { x: 910, y: 0 },
    ];
    const straight = [...ring, to].reduce((s, r) => s + overlapLength(direct, r), 0);
    expect(routed).toBeLessThan(straight);
    expect(routed).toBeCloseTo(56, 0);
  });

  it("same column: goes around the frames instead of through them", () => {
    const from = rect(0, 0);
    const to = rect(0, 88);
    const pts = routeWaypoints(from, to, [from, to]);
    expect(pts[0]).toEqual({ x: 110, y: 0 });
    expect(pts[pts.length - 1]).toEqual({ x: 110, y: 88 });
    expect(overlapLength(pts, from)).toBe(0);
    expect(overlapLength(pts, to)).toBe(0);
  });

  it("does not crash when source and target are the same rect", () => {
    const a = rect(0, 0);
    expect(() => routeLink(a, a, [a])).not.toThrow();
    expect(routeLink(a, a, [a]).midpoint).toEqual({ x: 110, y: 0 });
  });

  it("copes with overlapping nodes and many obstacles quickly", () => {
    const from = rect(0, 0);
    const to = rect(100, 20);
    const many: Rect[] = [];
    for (let c = 0; c < 6; c++) for (let r = 0; r < 10; r++) many.push(rect(c * 280, r * 88));
    const start = Date.now();
    const pts = routeWaypoints(from, to, [from, to, ...many]);
    expect(Date.now() - start).toBeLessThan(2000);
    expect(pts.length).toBeGreaterThanOrEqual(2);
  });
});

describe("routeLink", () => {
  it("is deterministic", () => {
    const from = rect(0, 0);
    const to = rect(560, 88);
    const obs = [from, to, rect(280, -40, 220, 150)];
    expect(routeLink(from, to, obs)).toEqual(routeLink(from, to, obs));
  });

  it("free case path starts and ends at the anchors with rounded corners", () => {
    const from = rect(0, 0);
    const to = rect(280, 0);
    const { d } = routeLink(from, to, [from, to]);
    expect(d).toBe("M 110 0 L 110 -10 Q 110 -20 120 -20 L 380 -20 Q 390 -20 390 -10 L 390 0");
  });

  it("midpoint lies on the path at half its arc length", () => {
    const from = rect(0, 0);
    const to = rect(560, 88);
    const obs = [from, to, rect(280, -40, 220, 150)];
    const { d, midpoint } = routeLink(from, to, obs);
    const pts = flatten(d);
    expect(distToPolyline(midpoint, pts)).toBeLessThan(0.5);
    const total = pathLength(pts);
    // arc length from the start to the midpoint
    let walked = 0;
    let found = false;
    for (let i = 1; i < pts.length && !found; i++) {
      const a = pts[i - 1];
      const b = pts[i];
      const seg = Math.hypot(b.x - a.x, b.y - a.y);
      if (distToPolyline(midpoint, [a, b]) < 0.01) {
        walked += Math.hypot(midpoint.x - a.x, midpoint.y - a.y);
        found = true;
      } else walked += seg;
    }
    expect(Math.abs(walked - total / 2)).toBeLessThan(1);
  });

  it("keeps the midpoint out of node frames when the path allows it", () => {
    const from = rect(0, 0);
    const to = rect(560, 0);
    const mid = rect(280, -40, 220, 150);
    const { midpoint } = routeLink(from, to, [from, to, mid]);
    for (const r of [from, to, mid]) {
      const inside = midpoint.x > r.x && midpoint.x < r.x + r.width && midpoint.y > r.y && midpoint.y < r.y + r.height;
      expect(inside).toBe(false);
    }
  });
});

/** A tree of `breadth` children per node, `levels` deep, laid out the way the canvas does. */
const bigMap = (breadth: number[], linkCount: number) => {
  const nodes: TMindmapNode[] = [
    { id: "n0", parent_id: null, text: "", position: 0, module_id: null, module_unavailable: false },
  ];
  let level = [nodes[0]];
  for (const count of breadth) {
    const next: TMindmapNode[] = [];
    for (const parent of level)
      for (let i = 0; i < count; i++) {
        const node = {
          id: `n${nodes.length}`,
          parent_id: parent.id,
          text: "",
          position: i,
          module_id: null,
          module_unavailable: false,
        };
        nodes.push(node);
        next.push(node);
      }
    level = next;
  }
  const positions = layoutTree(nodes, "ltr");
  const rects = Object.values(positions).map((p) => ({ x: p.x, y: p.y, width: NODE_WIDTH, height: NODE_HEIGHT }));
  const ids = nodes.map((n) => n.id);
  const links: [string, string][] = [];
  for (let i = 0; i < linkCount; i++) links.push([ids[(i * 37 + 5) % ids.length], ids[(i * 91 + 311) % ids.length]]);
  return { nodes, positions, rects, links };
};

describe("routing a large map", () => {
  it.each([
    ["266 nodes / 20 links", [5, 6, 8], 20, 350],
    ["711 nodes / 30 links", [10, 10, 6], 30, 1500],
  ])("%s stays within the frame budget", (_label, breadth, linkCount, budgetMs) => {
    const { positions, rects, links } = bigMap(breadth as number[], linkCount as number);
    const rectOf = (id: string) => ({ ...positions[id], width: NODE_WIDTH, height: NODE_HEIGHT });
    const start = performance.now();
    const routes = links.map(([a, b]) => routeLink(rectOf(a), rectOf(b), rects));
    const elapsed = performance.now() - start;
    console.info(`[perf] ${_label}: ${Math.round(elapsed)} ms`);
    for (const route of routes) expect(route.d.startsWith("M ")).toBe(true);
    expect(elapsed).toBeLessThan(budgetMs as number);
  });
});
