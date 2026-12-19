/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, waitFor } from "@testing-library/react";
import React from "react";
import { describe, expect, it, vi } from "vitest";

// recharts measures its container, which has no size in jsdom: give the chart a fixed one
vi.mock("recharts", async () => {
  const actual = await vi.importActual<typeof import("recharts")>("recharts");
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: React.ReactElement }) =>
      React.cloneElement(children, { width: 400, height: 240 } as never),
  };
});

import { BarChart } from "./root";

const data = [
  { key: "urgent", name: "Urgent", progress: 50 },
  { key: "low", name: "Low", progress: 100 },
];
const bars = [
  {
    key: "progress",
    label: "Progress",
    stackId: "one",
    fill: "#ef4444",
    textClassName: "",
    showPercentage: false,
    showTopBorderRadius: () => true,
    showBottomBorderRadius: () => true,
  },
];
const base = {
  data,
  bars,
  xAxis: { key: "name" as const },
  yAxis: { key: "progress" as const, domain: [0, 100] as [number, number] },
};

const ticks = (container: HTMLElement, axis: string) => [
  ...container.querySelectorAll(`${axis} .recharts-cartesian-axis-ticks text`),
];
const tickTexts = (container: HTMLElement, axis: string) => ticks(container, axis).map((node) => node.textContent);
/** The length of each horizontal bar. */
const barLengths = (container: HTMLElement) =>
  [...container.querySelectorAll(".recharts-bar-rectangle rect")].map((rect) => Number(rect.getAttribute("width")));

describe("BarChart", () => {
  it("keeps the names on the horizontal axis by default", () => {
    const { container } = render(<BarChart {...base} className="h-60 w-96" />);

    expect(tickTexts(container, ".recharts-xAxis")).toEqual(["Urgent", "Low"]);
  });

  it("can show every name even when they would not all fit side by side", () => {
    // give every measured text a width, so that six names of 90px do not fit in 400px
    const measure = vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({
      width: 90,
      height: 12,
      top: 0,
      left: 0,
      right: 90,
      bottom: 12,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    });
    const many = ["Urgent", "High", "Medium", "Low", "None", "Other"].map((name) => ({ key: name, name, progress: 1 }));
    try {
      const skipping = render(<BarChart {...base} data={many} className="h-60 w-96" />);
      const some = tickTexts(skipping.container, ".recharts-xAxis").length;
      skipping.unmount();

      const all = render(<BarChart {...base} data={many} xAxis={{ key: "name", interval: 0 }} className="h-60 w-96" />);
      expect(tickTexts(all.container, ".recharts-xAxis")).toHaveLength(6);
      expect(some).toBeLessThan(6);
    } finally {
      measure.mockRestore();
    }
  });

  it("lays the bars out horizontally: names down the side, values along the bottom", () => {
    const { container } = render(<BarChart {...base} orientation="horizontal" className="h-60 w-96" />);

    expect(tickTexts(container, ".recharts-yAxis")).toEqual(["Urgent", "Low"]);
    expect(tickTexts(container, ".recharts-xAxis")).not.toContain("Urgent");
    expect(tickTexts(container, ".recharts-xAxis")).toContain("100");
  });

  it("draws a bar as long as its value on a horizontal chart", async () => {
    const { container } = render(<BarChart {...base} orientation="horizontal" className="h-60 w-96" />);

    // the bars grow in when the chart appears
    await waitFor(() => expect(barLengths(container).length).toBe(2));
    const [half, full] = barLengths(container);
    expect(half).toBeGreaterThan(0);
    expect(full).toBeGreaterThan(half as number);
  });

  it("puts the names on the right, reading from the right, when reversed for right-to-left pages", () => {
    const { container } = render(<BarChart {...base} orientation="horizontal" reversed className="h-60 w-96" />);

    expect(ticks(container, ".recharts-yAxis")[0]?.getAttribute("text-anchor")).toBe("start");
    expect(ticks(container, ".recharts-xAxis").map((node) => node.textContent)).toContain("100");
  });

  it("keeps the anchor of a name physical: on a right-to-left page start would otherwise mean the right-hand side", () => {
    const { container } = render(<BarChart {...base} orientation="horizontal" reversed className="h-60 w-96" />);

    const name = ticks(container, ".recharts-yAxis")[0] as SVGTextElement;
    expect(name.style.direction).toBe("ltr");
    expect(name.style.unicodeBidi).toBe("plaintext");
  });

  it("draws reversed bars with a positive width, from the right edge of the plot", async () => {
    const { container } = render(<BarChart {...base} orientation="horizontal" reversed className="h-60 w-96" />);

    await waitFor(() => expect(barLengths(container).length).toBe(2));
    // a negative width is not drawn at all, so recharts' reversed (negative) width must be turned around
    const rects = [...container.querySelectorAll(".recharts-bar-rectangle rect")];
    for (const rect of rects) expect(Number(rect.getAttribute("width"))).toBeGreaterThan(0);
    const [half, full] = rects.map(
      (rect) => [Number(rect.getAttribute("x")), Number(rect.getAttribute("width"))] as const
    );
    // both end at the same (right-hand) edge, and the longer one reaches further left
    expect((half?.[0] ?? 0) + (half?.[1] ?? 0)).toBeCloseTo((full?.[0] ?? 0) + (full?.[1] ?? 0), 0);
    expect(full?.[0] ?? 0).toBeLessThan(half?.[0] ?? 0);
  });

  it("anchors the names to the end of the left-hand axis when not reversed", () => {
    const { container } = render(<BarChart {...base} orientation="horizontal" className="h-60 w-96" />);

    expect(ticks(container, ".recharts-yAxis")[0]?.getAttribute("text-anchor")).toBe("end");
  });
});
