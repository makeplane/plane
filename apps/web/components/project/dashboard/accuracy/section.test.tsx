/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { SWRConfig } from "swr";
import { beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.hoisted(() => vi.fn());
const flags = vi.hoisted(() => ({ values: {} as Record<string, boolean | undefined> }));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("./service", () => ({
  EstimateAccuracyService: class {
    retrieve = get;
  },
}));
vi.mock("./view", () => ({
  EstimateAccuracyView: ({ data }: { data: { selected_attribute_id: string } }) => (
    <div>FIGURES_{data.selected_attribute_id}</div>
  ),
}));
vi.mock("@/components/home/home-tabs-access", () => ({
  useWorkspaceFeatureAccess: (_slug: string, code: string) => ({ isLoading: false, allowed: flags.values[code] }),
}));
vi.mock("@plane/blocks/select", () => {
  type TProps = {
    getValues: () => { id: string; name: string }[];
    onChange: (value: string) => void;
  };
  return {
    Select: Object.assign(
      ({ getValues, onChange }: TProps) => (
        <>
          {getValues().map((option) => (
            <button key={option.id} type="button" onClick={() => onChange(option.id)}>
              pick {option.name}
            </button>
          ))}
        </>
      ),
      { Trigger: () => null }
    ),
  };
});

import { EstimateAccuracySection } from "./section";

const attributes = [
  { id: "points", name: "Points" },
  { id: "time", name: "Time" },
];
const answer = (selected: string) => ({ attributes, selected_attribute_id: selected, visible: true, report: {} });

const show = () =>
  render(
    <SWRConfig value={{ provider: () => new Map(), shouldRetryOnError: false }}>
      <EstimateAccuracySection workspaceSlug="acme" projectId="p1" />
    </SWRConfig>
  );

const settle = () => new Promise((resolve) => setTimeout(resolve, 50));

describe("EstimateAccuracySection", () => {
  beforeEach(() => {
    flags.values = { estimate_accuracy: true, estimate_spend: true };
    get.mockReset();
    get.mockResolvedValue(answer("points"));
  });

  it("shows the title and the figures of the primary attribute", async () => {
    show();

    expect(await screen.findByText("FIGURES_points")).toBeTruthy();
    expect(screen.getByText("project_dashboard.accuracy.title")).toBeTruthy();
    expect(get).toHaveBeenCalledWith("acme", "p1", undefined);
  });

  it.each(["estimate_accuracy", "estimate_spend"])("stays hidden without the %s flag", async (code) => {
    flags.values[code] = false;
    const { container } = show();
    await settle();

    expect(container.textContent).toBe("");
    expect(get).not.toHaveBeenCalled();
  });

  it("stays hidden when the project has no attribute", async () => {
    get.mockResolvedValue({ attributes: [], selected_attribute_id: null, visible: true, report: null });
    const { container } = show();
    await settle();

    expect(get).toHaveBeenCalled();
    expect(container.textContent).toBe("");
  });

  it("drops the previous attribute's figures while the next one loads", async () => {
    get.mockImplementation((_slug: string, _projectId: string, estimateId?: string) =>
      estimateId === "time" ? new Promise(() => undefined) : Promise.resolve(answer("points"))
    );
    show();
    await screen.findByText("FIGURES_points");

    fireEvent.click(screen.getByText("pick Time"));

    await waitFor(() => expect(screen.queryByText("FIGURES_points")).toBeNull());
    expect(screen.getByText("common.loading")).toBeTruthy();
    // the picker stays, so another attribute can still be chosen
    expect(screen.getByText("pick Points")).toBeTruthy();
    expect(get).toHaveBeenLastCalledWith("acme", "p1", "time");
  });

  it("renders nothing when the plan refuses", async () => {
    get.mockRejectedValue({ code: "feature_not_in_plan" });
    const { container } = show();
    await settle();

    expect(container.textContent).toBe("");
  });

  it("offers a retry after another failure", async () => {
    get.mockRejectedValue({ error: "boom" });
    show();

    expect(await screen.findByText("project_dashboard.accuracy.error")).toBeTruthy();
    get.mockResolvedValue(answer("points"));
    fireEvent.click(screen.getByText("project_dashboard.retry"));

    expect(await screen.findByText("FIGURES_points")).toBeTruthy();
  });
});
