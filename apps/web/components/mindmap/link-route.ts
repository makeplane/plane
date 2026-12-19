/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type Rect = { x: number; y: number; width: number; height: number };
export type Point = { x: number; y: number };
export type RouteOptions = {
  /** Clearance kept between a route and every node frame. */
  padding?: number;
  /** Length of the vertical stub at each anchor (the route leaves going up and arrives going down). */
  stub?: number;
  /** Corner rounding radius. */
  radius?: number;
};

const DEFAULT_PADDING = 8;
const DEFAULT_RADIUS = 12;
const MARGIN = 24;
const BEND_COST = 30;
const NEAR_FACTOR = 1.5;
const OVERLAP_COST = 1e6;
const MID_SEARCH_STEP = 10;

type Box = { x0: number; y0: number; x1: number; y1: number };

const DIRS = [
  { dx: 0, dy: -1 }, // up
  { dx: 1, dy: 0 }, // right
  { dx: 0, dy: 1 }, // down
  { dx: -1, dy: 0 }, // left
];

const sortedUnique = (values: number[]): number[] => {
  const list = [...new Set(values)].sort((a, b) => a - b); // oxlint-disable-line no-array-sort -- sorts a copy
  const out: number[] = [];
  for (const v of list) {
    const prev = out[out.length - 1];
    if (prev === undefined) out.push(v);
    else {
      if (v - prev >= 2) out.push((prev + v) / 2);
      out.push(v);
    }
  }
  return out;
};

/** Length of the axis-aligned segment a-b lying strictly inside the box. */
const segmentOverlap = (ax: number, ay: number, bx: number, by: number, box: Box): number => {
  if (ay === by) {
    if (ay <= box.y0 || ay >= box.y1) return 0;
    return Math.max(0, Math.min(Math.max(ax, bx), box.x1) - Math.max(Math.min(ax, bx), box.x0));
  }
  if (ax <= box.x0 || ax >= box.x1) return 0;
  return Math.max(0, Math.min(Math.max(ay, by), box.y1) - Math.max(Math.min(ay, by), box.y0));
};

class MinHeap {
  private items: { f: number; seq: number; id: number }[] = [];
  private counter = 0;
  get size() {
    return this.items.length;
  }
  push(f: number, id: number) {
    const items = this.items;
    items.push({ f, seq: this.counter++, id });
    let i = items.length - 1;
    while (i > 0) {
      const p = (i - 1) >> 1;
      if (this.less(items[i], items[p])) {
        [items[i], items[p]] = [items[p], items[i]];
        i = p;
      } else break;
    }
  }
  pop() {
    const items = this.items;
    const top = items[0];
    const last = items.pop()!;
    if (items.length > 0) {
      items[0] = last;
      let i = 0;
      for (;;) {
        const l = 2 * i + 1;
        const r = l + 1;
        let m = i;
        if (l < items.length && this.less(items[l], items[m])) m = l;
        if (r < items.length && this.less(items[r], items[m])) m = r;
        if (m === i) break;
        [items[i], items[m]] = [items[m], items[i]];
        i = m;
      }
    }
    return top;
  }
  private less(a: { f: number; seq: number }, b: { f: number; seq: number }) {
    return a.f < b.f || (a.f === b.f && a.seq < b.seq);
  }
}

/**
 * Orthogonal waypoints of a dashed link: from the top-centre anchor of `from` up, around the node frames,
 * and down into the top-centre anchor of `to`. A* over the grid formed by the padded frame edges; crossing a
 * padded frame is allowed only as a last resort and is priced per pixel, so the least-overlapping route wins.
 */
export const routeWaypoints = (from: Rect, to: Rect, obstacles: Rect[], options: RouteOptions = {}): Point[] => {
  const pad = options.padding ?? DEFAULT_PADDING;
  const stub = options.stub ?? pad;
  const sa = { x: from.x + from.width / 2, y: from.y };
  const ta = { x: to.x + to.width / 2, y: to.y };
  if (sa.x === ta.x && sa.y === ta.y) return [sa, ta];
  const s = { x: sa.x, y: sa.y - stub };
  const t = { x: ta.x, y: ta.y - stub };

  const seen = new Set<string>();
  const boxes: Box[] = [];
  for (const r of [...obstacles, from, to]) {
    const key = `${r.x},${r.y},${r.width},${r.height}`;
    if (seen.has(key)) continue;
    seen.add(key);
    boxes.push({ x0: r.x - pad, y0: r.y - pad, x1: r.x + r.width + pad, y1: r.y + r.height + pad });
  }

  const xsRaw = [s.x, t.x];
  const ysRaw = [s.y, t.y];
  for (const b of boxes) {
    xsRaw.push(b.x0, b.x1);
    ysRaw.push(b.y0, b.y1);
  }
  xsRaw.push(Math.min(...xsRaw) - MARGIN, Math.max(...xsRaw) + MARGIN);
  ysRaw.push(Math.min(...ysRaw) - MARGIN, Math.max(...ysRaw) + MARGIN);
  const xs = sortedUnique(xsRaw);
  const ys = sortedUnique(ysRaw);
  const nx = xs.length;
  const ny = ys.length;
  const six = xs.indexOf(s.x);
  const siy = ys.indexOf(s.y);
  const tix = xs.indexOf(t.x);
  const tiy = ys.indexOf(t.y);

  const edgeCost = (ax: number, ay: number, bx: number, by: number): number => {
    const length = Math.abs(bx - ax) + Math.abs(by - ay);
    const mx = (ax + bx) / 2;
    const my = (ay + by) / 2;
    let overlap = 0;
    let near = false;
    for (const b of boxes) {
      overlap += segmentOverlap(ax, ay, bx, by, b);
      if (mx > b.x0 - pad && mx < b.x1 + pad && my > b.y0 - pad && my < b.y1 + pad) near = true;
    }
    return length * (near ? NEAR_FACTOR : 1) + overlap * OVERLAP_COST;
  };

  const states = nx * ny * 4;
  const g = new Float64Array(states).fill(Infinity);
  const parent = new Int32Array(states).fill(-1);
  const closed = new Uint8Array(states);
  const stateOf = (ix: number, iy: number, dir: number) => (iy * nx + ix) * 4 + dir;
  const heuristic = (ix: number, iy: number) => Math.abs(xs[ix] - t.x) + Math.abs(ys[iy] - t.y);

  const heap = new MinHeap();
  const startState = stateOf(six, siy, 0);
  g[startState] = 0;
  heap.push(heuristic(six, siy), startState);

  let best = Infinity;
  let bestState = -1;
  while (heap.size > 0) {
    const { f, id } = heap.pop();
    if (f >= best) break;
    if (closed[id]) continue;
    closed[id] = 1;
    const dir = id % 4;
    const cell = (id - dir) / 4;
    const ix = cell % nx;
    const iy = (cell - ix) / nx;
    if (ix === tix && iy === tiy) {
      // The route must come down into the anchor; arriving upwards would retrace the stub.
      if (dir === 0) continue;
      const total = g[id] + (dir === 2 ? 0 : BEND_COST);
      if (total < best) {
        best = total;
        bestState = id;
      }
      continue;
    }
    for (let d2 = 0; d2 < 4; d2++) {
      if (d2 === (dir + 2) % 4) continue;
      const jx = ix + DIRS[d2].dx;
      const jy = iy + DIRS[d2].dy;
      if (jx < 0 || jy < 0 || jx >= nx || jy >= ny) continue;
      const next = stateOf(jx, jy, d2);
      if (closed[next]) continue;
      const cost = g[id] + edgeCost(xs[ix], ys[iy], xs[jx], ys[jy]) + (d2 === dir ? 0 : BEND_COST);
      if (cost < g[next]) {
        g[next] = cost;
        parent[next] = id;
        heap.push(cost + heuristic(jx, jy), next);
      }
    }
  }

  const raw: Point[] = [];
  if (bestState >= 0) {
    for (let st = bestState; st !== -1; st = parent[st]) {
      const cell = (st - (st % 4)) / 4;
      const ix = cell % nx;
      raw.push({ x: xs[ix], y: ys[(cell - ix) / nx] });
    }
    raw.reverse();
  } else raw.push(s, t);

  const all = [sa, ...raw, ta];
  const out: Point[] = [];
  for (const p of all) {
    const last = out[out.length - 1];
    if (last && last.x === p.x && last.y === p.y) continue;
    const prev = out[out.length - 2];
    if (prev && last && (prev.x === last.x) === (last.x === p.x) && (prev.y === last.y) === (last.y === p.y)) {
      out[out.length - 1] = p; // collinear: extend the previous segment
      continue;
    }
    out.push(p);
  }
  return out;
};

const fmt = (n: number): string => String(Math.round(n * 100) / 100 + 0);

const unit = (from: Point, to: Point): Point => {
  const len = Math.hypot(to.x - from.x, to.y - from.y) || 1;
  return { x: (to.x - from.x) / len, y: (to.y - from.y) / len };
};

/** SVG path through the waypoints with quadratic-rounded corners, plus the flattened outline for measuring. */
const roundedPath = (pts: Point[], maxRadius: number): { d: string; flat: Point[] } => {
  let d = `M ${fmt(pts[0].x)} ${fmt(pts[0].y)}`;
  const flat: Point[] = [pts[0]];
  for (let i = 1; i < pts.length - 1; i++) {
    const a = pts[i - 1];
    const v = pts[i];
    const b = pts[i + 1];
    const r = Math.min(maxRadius, Math.hypot(a.x - v.x, a.y - v.y) / 2, Math.hypot(b.x - v.x, b.y - v.y) / 2);
    const ua = unit(v, a);
    const ub = unit(v, b);
    const p1 = { x: v.x + ua.x * r, y: v.y + ua.y * r };
    const p2 = { x: v.x + ub.x * r, y: v.y + ub.y * r };
    d += ` L ${fmt(p1.x)} ${fmt(p1.y)} Q ${fmt(v.x)} ${fmt(v.y)} ${fmt(p2.x)} ${fmt(p2.y)}`;
    flat.push(p1);
    for (let k = 1; k <= 8; k++) {
      const u = k / 8;
      flat.push({
        x: (1 - u) * (1 - u) * p1.x + 2 * (1 - u) * u * v.x + u * u * p2.x,
        y: (1 - u) * (1 - u) * p1.y + 2 * (1 - u) * u * v.y + u * u * p2.y,
      });
    }
  }
  const end = pts[pts.length - 1];
  d += ` L ${fmt(end.x)} ${fmt(end.y)}`;
  flat.push(end);
  return { d, flat };
};

const pointAt = (flat: Point[], cumulative: number[], distance: number): Point => {
  for (let i = 1; i < flat.length; i++) {
    if (distance <= cumulative[i]) {
      const span = cumulative[i] - cumulative[i - 1] || 1;
      const u = (distance - cumulative[i - 1]) / span;
      return { x: flat[i - 1].x + (flat[i].x - flat[i - 1].x) * u, y: flat[i - 1].y + (flat[i].y - flat[i - 1].y) * u };
    }
  }
  return flat[flat.length - 1];
};

/**
 * Route of a dashed link as an SVG path with rounded corners, and the point on it where the label sits:
 * the arc-length midpoint, nudged along the path when that spot lies inside a node frame.
 */
export const routeLink = (
  from: Rect,
  to: Rect,
  obstacles: Rect[],
  options: RouteOptions = {}
): { d: string; midpoint: Point } => {
  const pts = routeWaypoints(from, to, obstacles, options);
  const { d, flat } = roundedPath(pts, options.radius ?? DEFAULT_RADIUS);
  const cumulative = [0];
  for (let i = 1; i < flat.length; i++)
    cumulative.push(cumulative[i - 1] + Math.hypot(flat[i].x - flat[i - 1].x, flat[i].y - flat[i - 1].y));
  const total = cumulative[cumulative.length - 1];
  const frames = [...obstacles, from, to];
  const inFrame = (p: Point) =>
    frames.some((r) => p.x > r.x && p.x < r.x + r.width && p.y > r.y && p.y < r.y + r.height);
  const half = total / 2;
  let midpoint = pointAt(flat, cumulative, half);
  if (inFrame(midpoint)) {
    for (let off = MID_SEARCH_STEP; off <= half; off += MID_SEARCH_STEP) {
      const after = pointAt(flat, cumulative, half + off);
      if (!inFrame(after)) {
        midpoint = after;
        break;
      }
      const before = pointAt(flat, cumulative, half - off);
      if (!inFrame(before)) {
        midpoint = before;
        break;
      }
    }
  }
  return { d, midpoint: { x: Math.round(midpoint.x * 100) / 100 + 0, y: Math.round(midpoint.y * 100) / 100 + 0 } };
};
