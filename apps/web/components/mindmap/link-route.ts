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
/** Only frames within this distance of the two anchors can matter; the rest are ignored (keeps big maps fast). */
const REGION_MARGINS = [360, 120];
/** Grid size (columns x rows of padded frame edges) above which a margin is too wide and the next one is tried. */
const MAX_CELLS = 60_000;
/** Safety valve: A* gives up (and the simple lane route is used) after popping this many states. */
const MAX_EXPANSIONS = 400_000;
const CACHE_LIMIT = 600;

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

const lowerBound = (arr: number[], value: number): number => {
  // first index whose element is >= value
  let lo = 0;
  let hi = arr.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (arr[mid] < value) lo = mid + 1;
    else hi = mid;
  }
  return lo;
};

const upperBound = (arr: number[], value: number): number => {
  // first index whose element is > value
  let lo = 0;
  let hi = arr.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (arr[mid] <= value) lo = mid + 1;
    else hi = mid;
  }
  return lo;
};

/** Counts, per cell of a width x height grid, how many inclusive index rectangles cover it (2D difference array). */
class CoverGrid {
  private diff: Int32Array;
  constructor(
    private width: number,
    private height: number
  ) {
    this.diff = new Int32Array((width + 1) * (height + 1));
  }
  add(x0: number, x1: number, y0: number, y1: number) {
    if (x0 > x1 || y0 > y1 || x1 < 0 || y1 < 0 || x0 >= this.width || y0 >= this.height) return;
    const w1 = this.width + 1;
    const ax = Math.max(0, x0);
    const ay = Math.max(0, y0);
    const bx = Math.min(this.width - 1, x1);
    const by = Math.min(this.height - 1, y1);
    this.diff[ay * w1 + ax] += 1;
    this.diff[ay * w1 + bx + 1] -= 1;
    this.diff[(by + 1) * w1 + ax] -= 1;
    this.diff[(by + 1) * w1 + bx + 1] += 1;
  }
  /** Prefix-summed counts, row-major width x height. */
  counts(): Int32Array {
    const { width, height, diff } = this;
    const w1 = width + 1;
    const out = new Int32Array(width * height);
    for (let y = 0; y < height; y++)
      for (let x = 0; x < width; x++) {
        const above = y > 0 ? out[(y - 1) * width + x] : 0;
        const left = x > 0 ? out[y * width + x - 1] : 0;
        const diag = x > 0 && y > 0 ? out[(y - 1) * width + x - 1] : 0;
        out[y * width + x] = diff[y * w1 + x] + above + left - diag;
      }
    return out;
  }
}

const intersects = (r: Rect, region: Box, pad: number): boolean =>
  r.x + r.width + pad > region.x0 && r.x - pad < region.x1 && r.y + r.height + pad > region.y0 && r.y - pad < region.y1;

const dedupeBoxes = (rects: Rect[], pad: number): Box[] => {
  const seen = new Set<string>();
  const boxes: Box[] = [];
  for (const r of rects) {
    const key = `${r.x},${r.y},${r.width},${r.height}`;
    if (seen.has(key)) continue;
    seen.add(key);
    boxes.push({ x0: r.x - pad, y0: r.y - pad, x1: r.x + r.width + pad, y1: r.y + r.height + pad });
  }
  return boxes;
};

const buildAxes = (boxes: Box[], s: Point, t: Point) => {
  const xsRaw = [s.x, t.x];
  const ysRaw = [s.y, t.y];
  for (const b of boxes) {
    xsRaw.push(b.x0, b.x1);
    ysRaw.push(b.y0, b.y1);
  }
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (const v of xsRaw) {
    if (v < minX) minX = v;
    if (v > maxX) maxX = v;
  }
  for (const v of ysRaw) {
    if (v < minY) minY = v;
    if (v > maxY) maxY = v;
  }
  xsRaw.push(minX - MARGIN, maxX + MARGIN);
  ysRaw.push(minY - MARGIN, maxY + MARGIN);
  return { xs: sortedUnique(xsRaw), ys: sortedUnique(ysRaw) };
};

/** The area around both nodes (and their stubs) inside which frames can influence a route. */
const regionAround = (from: Rect, to: Rect, stub: number, margin: number): Box => ({
  x0: Math.min(from.x, to.x) - margin,
  y0: Math.min(from.y, to.y) - stub - margin,
  x1: Math.max(from.x + from.width, to.x + to.width) + margin,
  y1: Math.max(from.y + from.height, to.y + to.height) + margin,
});

/** The route used when the grid is too big or A* runs out of budget: up, across at a lane above both nodes, down. */
const laneWaypoints = (sa: Point, ta: Point, s: Point, t: Point): Point[] => {
  const laneY = Math.min(s.y, t.y) - MARGIN;
  return [sa, s, { x: s.x, y: laneY }, { x: t.x, y: laneY }, t, ta];
};

/**
 * Orthogonal waypoints of a dashed link: from the top-centre anchor of `from` up, around the node frames,
 * and down into the top-centre anchor of `to`. A* over the grid formed by the padded frame edges; crossing a
 * padded frame is allowed only as a last resort and is priced per pixel, so the least-overlapping route wins.
 * Only frames near the two anchors are considered, edge prices come from precomputed arrays, and a grid or search
 * budget falls back to a simple lane route, so large maps stay fast.
 */
export const routeWaypoints = (from: Rect, to: Rect, obstacles: Rect[], options: RouteOptions = {}): Point[] => {
  const pad = options.padding ?? DEFAULT_PADDING;
  const stub = options.stub ?? pad;
  const sa = { x: from.x + from.width / 2, y: from.y };
  const ta = { x: to.x + to.width / 2, y: to.y };
  if (sa.x === ta.x && sa.y === ta.y) return [sa, ta];
  const s = { x: sa.x, y: sa.y - stub };
  const t = { x: ta.x, y: ta.y - stub };

  for (const margin of REGION_MARGINS) {
    const region = regionAround(from, to, stub, margin);
    const boxes = dedupeBoxes([...obstacles.filter((r) => intersects(r, region, pad)), from, to], pad);
    const found = searchRoute(boxes, s, t, pad);
    if (found === "too-big") continue;
    return finishWaypoints(sa, ta, found ?? [s, t]);
  }
  return finishWaypoints(sa, ta, laneWaypoints(sa, ta, s, t).slice(1, -1));
};

/** A* over the padded-frame grid. Returns the grid points, null when no route was found, "too-big" over budget. */
const searchRoute = (boxes: Box[], s: Point, t: Point, pad: number): Point[] | null | "too-big" => {
  const { xs, ys } = buildAxes(boxes, s, t);
  const nx = xs.length;
  const ny = ys.length;
  if (nx * ny > MAX_CELLS) return "too-big";
  const six = xs.indexOf(s.x);
  const siy = ys.indexOf(s.y);
  const tix = xs.indexOf(t.x);
  const tiy = ys.indexOf(t.y);

  // Horizontal edge (ix, iy) joins column ix and ix + 1 on row iy; vertical edge joins row iy and iy + 1 on column ix.
  const midX = xs.slice(0, -1).map((x, i) => (x + xs[i + 1]) / 2);
  const midY = ys.slice(0, -1).map((y, i) => (y + ys[i + 1]) / 2);
  const hOverlap = new CoverGrid(nx - 1, ny);
  const vOverlap = new CoverGrid(nx, ny - 1);
  const hNear = new CoverGrid(nx - 1, ny);
  const vNear = new CoverGrid(nx, ny - 1);
  for (const b of boxes) {
    const bx0 = xs.indexOf(b.x0);
    const bx1 = xs.indexOf(b.x1);
    const by0 = ys.indexOf(b.y0);
    const by1 = ys.indexOf(b.y1);
    hOverlap.add(bx0, bx1 - 1, by0 + 1, by1 - 1);
    vOverlap.add(bx0 + 1, bx1 - 1, by0, by1 - 1);
    const nearX0 = upperBound(midX, b.x0 - pad);
    const nearX1 = lowerBound(midX, b.x1 + pad) - 1;
    const nearY0 = upperBound(ys, b.y0 - pad);
    const nearY1 = lowerBound(ys, b.y1 + pad) - 1;
    hNear.add(nearX0, nearX1, nearY0, nearY1);
    const nearVX0 = upperBound(xs, b.x0 - pad);
    const nearVX1 = lowerBound(xs, b.x1 + pad) - 1;
    const nearVY0 = upperBound(midY, b.y0 - pad);
    const nearVY1 = lowerBound(midY, b.y1 + pad) - 1;
    vNear.add(nearVX0, nearVX1, nearVY0, nearVY1);
  }
  const hOverlapCount = hOverlap.counts();
  const vOverlapCount = vOverlap.counts();
  const hNearCount = hNear.counts();
  const vNearCount = vNear.counts();

  // dir: 0 up, 1 right, 2 down, 3 left. Cost of the step leaving (ix, iy) in direction dir to the neighbour.
  const stepCost = (ix: number, iy: number, dir: number): number => {
    let length: number;
    let overlap: number;
    let near: number;
    if (dir === 1 || dir === 3) {
      const e = dir === 1 ? ix : ix - 1;
      length = xs[e + 1] - xs[e];
      overlap = hOverlapCount[iy * (nx - 1) + e];
      near = hNearCount[iy * (nx - 1) + e];
    } else {
      const e = dir === 2 ? iy : iy - 1;
      length = ys[e + 1] - ys[e];
      overlap = vOverlapCount[e * nx + ix];
      near = vNearCount[e * nx + ix];
    }
    return length * (near > 0 ? NEAR_FACTOR : 1) + length * overlap * OVERLAP_COST;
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
  let expansions = 0;
  while (heap.size > 0) {
    const { f, id } = heap.pop();
    if (f >= best) break;
    if (closed[id]) continue;
    closed[id] = 1;
    if (++expansions > MAX_EXPANSIONS) return "too-big";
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
      const cost = g[id] + stepCost(ix, iy, d2) + (d2 === dir ? 0 : BEND_COST);
      if (cost < g[next]) {
        g[next] = cost;
        parent[next] = id;
        heap.push(cost + heuristic(jx, jy), next);
      }
    }
  }

  if (bestState < 0) return null;
  const raw: Point[] = [];
  for (let st = bestState; st !== -1; st = parent[st]) {
    const cell = (st - (st % 4)) / 4;
    const ix = cell % nx;
    raw.push({ x: xs[ix], y: ys[(cell - ix) / nx] });
  }
  return raw.reverse(); // oxlint-disable-line no-array-reverse -- raw is a local array
};

/** Wraps the grid points with the anchors and drops duplicate and collinear points. */
const finishWaypoints = (sa: Point, ta: Point, raw: Point[]): Point[] => {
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

/** Routes memoised per link: keyed by both rects, the options and every frame near them, so an unrelated edit reuses them. */
const routeCache = new Map<string, { d: string; midpoint: Point }>();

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
  const pad = options.padding ?? DEFAULT_PADDING;
  const region = regionAround(from, to, options.stub ?? pad, REGION_MARGINS[0]);
  const nearby = obstacles.filter((r) => intersects(r, region, pad));
  const key = JSON.stringify([from, to, options, nearby]);
  const cached = routeCache.get(key);
  if (cached) return cached;
  const result = computeLink(from, to, nearby, options);
  if (routeCache.size >= CACHE_LIMIT) routeCache.delete(routeCache.keys().next().value!);
  routeCache.set(key, result);
  return result;
};

const computeLink = (
  from: Rect,
  to: Rect,
  obstacles: Rect[],
  options: RouteOptions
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
