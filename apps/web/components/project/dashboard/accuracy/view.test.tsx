/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const translate = vi.hoisted(() => vi.fn((key: string, _params?: Record<string, unknown>) => key));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: translate }) }));
vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));

import type { TAccuracyReport, TEstimateAccuracy } from "./service";
import { EstimateAccuracyView } from "./view";

const report: TAccuracyReport = {
  completed: 12,
  without_estimate: 4,
  without_spend: 3,
  measured: 5,
  accurate: 2,
  over: 1,
  under: 2,
  accurate_percent: 40,
  total_deviation_percent: 18,
  by_estimate: [{ label: "13", items: 5, accurate: 2, over: 1, under: 2, average_spend: 6.5 }],
  largest_misses: [
    {
      id: "i1",
      name: "Checkout page",
      sequence_id: 12,
      estimate: "13",
      spend: "5",
      deviation_percent: -62,
      steps: null,
    },
  ],
};

const show = (data: Partial<TEstimateAccuracy>, changes: Partial<TAccuracyReport> = {}) =>
  render(
    <EstimateAccuracyView
      workspaceSlug="acme"
      projectId="p1"
      data={{
        attributes: [],
        selected_attribute_id: "e1",
        visible: true,
        project_identifier: "DSH",
        report: { ...report, ...changes },
        ...data,
      }}
    />
  );

describe("EstimateAccuracyView", () => {
  it("shows the four figures and the coverage line", () => {
    show({});

    expect(screen.getByText("40%")).toBeTruthy();
    expect(screen.getByText(/\+18%/)).toBeTruthy();
    expect(screen.getByTestId("accuracy-over").textContent).toContain("1");
    expect(screen.getByTestId("accuracy-under").textContent).toContain("2");
    expect(screen.getByText("project_dashboard.accuracy.measured")).toBeTruthy();
  });

  it("has no total deviation when the attribute cannot be added up", () => {
    show({}, { total_deviation_percent: null });

    expect(screen.queryByText("project_dashboard.accuracy.deviation")).toBeNull();
    expect(screen.getByText("40%")).toBeTruthy();
  });

  it("shows how each estimated value turned out", () => {
    show({});

    expect(screen.getByText("project_dashboard.accuracy.by_value")).toBeTruthy();
    expect(screen.getByRole("img", { name: /13/ })).toBeTruthy();
  });

  it("links a miss to its work item", () => {
    show({});

    expect(screen.getByRole("link").getAttribute("href")).toBe("/acme/browse/DSH-12/");
    expect(screen.getByText(/-62%/)).toBeTruthy();
  });

  it("says there is not enough data instead of showing figures", () => {
    show({}, { measured: 0, accurate_percent: null, by_estimate: [], largest_misses: [] });

    expect(screen.getByText("project_dashboard.accuracy.no_data")).toBeTruthy();
    expect(screen.getByText("project_dashboard.accuracy.measured")).toBeTruthy();
    expect(screen.queryByTestId("accuracy-over")).toBeNull();
  });

  it("warns about a sample under five, and not from five on", () => {
    const { unmount } = show({}, { measured: 4 });
    expect(screen.getByText("project_dashboard.accuracy.small_sample")).toBeTruthy();
    unmount();

    show({}, { measured: 5 });
    expect(screen.queryByText("project_dashboard.accuracy.small_sample")).toBeNull();
  });

  it.each([
    ["days", { type: "time", time_unit: "day", currency: "" }, ["13d", "5d", "6.5d"]],
    ["money", { type: "cost", time_unit: "", currency: "USD" }, ["13 USD", "5 USD", "6.5 USD"]],
  ] as const)(
    "writes %s with their unit, as the rest of the product does",
    (_name, unit, [estimate, spend, average]) => {
      translate.mockClear();
      show({ attributes: [{ id: "e1", name: "Attribute", is_primary: true, ...unit }] });

      expect(screen.getByText(estimate)).toBeTruthy();
      expect(translate).toHaveBeenCalledWith("project_dashboard.accuracy.average", { value: average });
      expect(translate).toHaveBeenCalledWith("project_dashboard.accuracy.estimated_spent", { estimate, spend });
    }
  );

  it("does not cut a long value off", () => {
    show(
      { attributes: [{ id: "e1", name: "Cost", type: "cost", is_primary: true, time_unit: "", currency: "USD" }] },
      { by_estimate: [{ label: "4800000", items: 1, accurate: 1, over: 0, under: 0, average_spend: 4800000 }] }
    );

    expect(screen.getByText("4,800,000 USD").className).not.toContain("truncate");
  });

  it("says cost cannot be seen", () => {
    show({ visible: false, report: null });

    expect(screen.getByText("project_dashboard.accuracy.cost_hidden")).toBeTruthy();
  });
});
