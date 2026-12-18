// Run: node --test apps/web/core/components/portfolios/*.test.mjs   (Node 22 strips TS types natively)
import test from "node:test";
import assert from "node:assert/strict";
import { barGeometry, buildRange, dayIndex, isPastDue, monthSegments, parseDay } from "./timeline-math.ts";
import { computeProgress, expectedPercent } from "./progress-math.ts";

const proj = (start, target, milestones = []) => ({ planning: { start_date: start, target_date: target }, milestones });
const TODAY = "2026-06-15";

test("range = min(start,today)-7 .. max(target,milestone,today)+14", () => {
  const r = buildRange([proj("2026-06-01", "2026-07-10", [{ target_date: "2026-08-01" }])], TODAY);
  assert.equal(r.start, parseDay("2026-05-25"));
  assert.equal(r.end, parseDay("2026-08-15"));
  assert.equal(r.days, r.end - r.start + 1);
  const empty = buildRange([proj(null, null)], TODAY);
  assert.equal(empty.start, parseDay("2026-06-08"));
  assert.equal(empty.end, parseDay("2026-06-29"));
});

test("bar width is inclusive of both ends", () => {
  const r = buildRange([proj("2026-06-01", "2026-06-10")], TODAY);
  const g = barGeometry(proj("2026-06-01", "2026-06-10"), r, "week", TODAY);
  assert.equal(g.kind, "bar");
  assert.equal(g.width, 10 * 32);
  assert.equal(g.left, dayIndex(r, "2026-06-01") * 32);
  assert.equal(barGeometry(proj("2026-06-05", "2026-06-05"), r, "month", TODAY).width, 10);
  assert.equal(barGeometry(proj("2026-06-01", "2026-06-14"), r, "quarter", TODAY).width, 14 * (18 / 7));
});

test("start-only is an open bar to today, target-only a marker, no dates none", () => {
  const r = buildRange([proj("2026-06-01", null)], TODAY);
  const open = barGeometry(proj("2026-06-01", null), r, "week", TODAY);
  assert.equal(open.kind, "open");
  assert.equal(open.width, 15 * 32);
  const m = barGeometry(proj(null, "2026-06-20"), r, "week", TODAY);
  assert.equal(m.kind, "marker");
  assert.equal(m.left, dayIndex(r, "2026-06-20") * 32);
  assert.equal(barGeometry(proj(null, null), r, "week", TODAY).kind, "none");
});

test("a project ending today is not past due", () => {
  assert.equal(isPastDue(TODAY, TODAY), false);
  assert.equal(isPastDue("2026-06-14", TODAY), true);
  assert.equal(isPastDue(null, TODAY), false);
});

test("month segments cover the range exactly", () => {
  const r = buildRange([proj("2026-01-20", "2026-03-10")], TODAY);
  const segs = monthSegments(r, "month");
  assert.equal(segs.reduce((a, s) => a + s.width, 0), r.days * 10);
  assert.equal(segs[0].label, "Tháng 1/2026");
});

test("expected percent", () => {
  assert.equal(expectedPercent("2026-06-01", "2026-06-30", "2026-06-15"), 50);
  assert.equal(expectedPercent("2026-06-20", "2026-06-30", TODAY), null);
  assert.equal(expectedPercent(null, "2026-06-30", TODAY), null);
  assert.equal(expectedPercent("2026-06-01", "2026-06-10", TODAY), 100);
});

const now = new Date("2026-06-15T12:00:00").getTime();
const p = (o = {}) => ({
  planning: { state: "execution", priority: "none", start_date: "2026-06-01", target_date: "2026-06-30" },
  progress: { percent: 50 },
  is_overdue: false,
  last_activity_at: "2026-06-14T10:00:00",
  ...o,
});

test("status precedence", () => {
  assert.equal(computeProgress(p(), TODAY, now).status, "ontrack");
  assert.equal(computeProgress(p({ progress: { percent: 100 }, is_overdue: true }), TODAY, now).status, "done");
  assert.equal(computeProgress(p({ planning: { ...p().planning, state: "completed" } }), TODAY, now).status, "done");
  assert.equal(computeProgress(p({ is_overdue: true }), TODAY, now).status, "overdue");
  assert.equal(computeProgress(p({ progress: { percent: 30 } }), TODAY, now).status, "behind");
  assert.equal(computeProgress(p({ progress: { percent: 35 } }), TODAY, now).status, "ontrack");
  assert.equal(computeProgress(p({ last_activity_at: null }), TODAY, now).status, "stalled");
  assert.equal(computeProgress(p({ last_activity_at: "2026-05-20T00:00:00" }), TODAY, now).status, "stalled");
  assert.equal(
    computeProgress(p({ last_activity_at: null, planning: { ...p().planning, state: "cancelled" } }), TODAY, now).status,
    "ontrack"
  );
});
