/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import {
  PRIORITY_CHART_COLORS,
  STATE_GROUP_CHART_COLORS,
  clampPercent,
  donutArcs,
  groupModulesByLevel,
  moduleStatusKey,
  progressTone,
} from "./home-project-report.helpers";
import type { TModuleReportRow } from "./home-project-report.service";

const module = (id: string, level: TModuleReportRow["level"]): TModuleReportRow => ({
  id,
  name: id,
  level,
  status: "planned",
  parent_id: null,
  work_items: 0,
  done_work_items: 0,
  value: null,
  done_value: null,
  progress: 0,
});

describe("groupModulesByLevel", () => {
  it("puts each module under its level and keeps the order the server sent", () => {
    const groups = groupModulesByLevel([module("e1", "epic"), module("f1", "feature"), module("e2", "epic")]);

    expect(groups.epic.map((row) => row.id)).toEqual(["e1", "e2"]);
    expect(groups.feature.map((row) => row.id)).toEqual(["f1"]);
  });

  it("returns every level, even when there are no modules", () => {
    const groups = groupModulesByLevel([]);

    expect(groups).toEqual({ epic: [], story: [], feature: [] });
  });
});

describe("moduleStatusKey", () => {
  it("turns the server's hyphenated status into the locale key form", () => {
    expect(moduleStatusKey("in-progress")).toBe("in_progress");
    expect(moduleStatusKey("completed")).toBe("completed");
  });
});

describe("clampPercent", () => {
  it("keeps the bar width between 0 and 100", () => {
    expect(clampPercent(-5)).toBe(0);
    expect(clampPercent(42.4)).toBe(42);
    expect(clampPercent(140)).toBe(100);
  });
});

describe("progressTone", () => {
  it("colours a figure by how far it has got", () => {
    expect(progressTone(0)).toBe("danger");
    expect(progressTone(40)).toBe("warning");
    expect(progressTone(80)).toBe("info");
    expect(progressTone(100)).toBe("success");
  });
});

describe("donutArcs", () => {
  const colors = { a: "#111", b: "#222" };

  it("sizes each arc by its share of the total and offsets it by the arcs before", () => {
    const arcs = donutArcs({ a: 1, b: 3 }, colors, 100);

    expect(arcs).toHaveLength(2);
    expect(arcs[0]).toMatchObject({ key: "a", dash: 25, offset: 0, color: "#111" });
    expect(arcs[1]).toMatchObject({ key: "b", dash: 75, offset: -25, color: "#222" });
  });

  it("leaves out zero counts and returns nothing for an empty chart", () => {
    expect(donutArcs({ a: 0, b: 2 }, colors, 100).map((arc) => arc.key)).toEqual(["b"]);
    expect(donutArcs({ a: 0, b: 0 }, colors, 100)).toEqual([]);
  });
});

describe("work item chart colours", () => {
  it("has a colour for every state group and every priority", () => {
    for (const group of ["backlog", "unstarted", "started", "completed", "cancelled"]) {
      expect(STATE_GROUP_CHART_COLORS[group], group).toMatch(/^#/);
    }
    for (const priority of ["urgent", "high", "medium", "low", "none"]) {
      expect(PRIORITY_CHART_COLORS[priority], priority).toMatch(/^#/);
    }
  });
});
