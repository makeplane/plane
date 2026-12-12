/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { SWRConfig } from "swr";
import { beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.hoisted(() => vi.fn());

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("./service", () => ({
  CompanyDashboardService: class {
    retrieve = get;
  },
}));
vi.mock("./view", () => ({
  CompanyDashboardView: ({ data }: { data: { days: number; scope: string } }) => (
    <div>
      FIGURES_{data.days}_{data.scope}
    </div>
  ),
}));
vi.mock("@plane/blocks/select", () => {
  type TProps = {
    getValues: () => { slug: string; name: string }[];
    onChange: (value: string) => void;
  };
  return {
    Select: Object.assign(
      ({ getValues, onChange }: TProps) => (
        <>
          {getValues().map((option) => (
            <button key={option.slug} type="button" onClick={() => onChange(option.slug)}>
              pick {option.name}
            </button>
          ))}
        </>
      ),
      { Trigger: () => null }
    ),
  };
});

import { CompanyDashboardRoot } from "./root";

const answer = (params: { days: number; workspace?: string }) => ({
  days: params.days,
  scope: params.workspace ?? "all",
  workspaces: [{ slug: "acme", name: "Acme" }],
});

const show = () =>
  render(
    <SWRConfig value={{ provider: () => new Map(), errorRetryInterval: 0, errorRetryCount: 0 }}>
      <CompanyDashboardRoot />
    </SWRConfig>
  );

describe("CompanyDashboardRoot", () => {
  beforeEach(() => {
    get.mockReset();
    get.mockImplementation(async (params) => answer(params));
  });

  it("asks for the last 30 days of every workspace", async () => {
    show();

    expect(await screen.findByText("FIGURES_30_all")).toBeTruthy();
    expect(get).toHaveBeenCalledWith({ days: 30 });
  });

  it("asks again for the picked period and workspace", async () => {
    show();
    await screen.findByText("FIGURES_30_all");

    fireEvent.click(screen.getByRole("button", { name: "company_dashboard.days_90" }));
    expect(await screen.findByText("FIGURES_90_all")).toBeTruthy();
    expect(get).toHaveBeenLastCalledWith({ days: 90 });

    fireEvent.click(screen.getByRole("button", { name: "pick Acme" }));
    expect(await screen.findByText("FIGURES_90_acme")).toBeTruthy();
    expect(get).toHaveBeenLastCalledWith({ days: 90, workspace: "acme" });

    fireEvent.click(screen.getByRole("button", { name: "pick company_dashboard.all_workspaces" }));
    expect(await screen.findByText("FIGURES_90_all")).toBeTruthy();
  });

  it("does not show the figures of the previous choice while the new one loads", async () => {
    show();
    await screen.findByText("FIGURES_30_all");
    get.mockImplementation(() => new Promise(() => {}));

    fireEvent.click(screen.getByRole("button", { name: "company_dashboard.days_90" }));

    expect(screen.queryByText("FIGURES_30_all")).toBeNull();
    expect(screen.getByRole("status")).toBeTruthy();
    expect(screen.getByRole("button", { name: "company_dashboard.days_30" })).toBeTruthy();
  });

  it("offers to try again after a failure", async () => {
    get.mockRejectedValueOnce({ status: 500 });
    show();

    fireEvent.click(await screen.findByRole("button", { name: "project_dashboard.retry" }));

    expect(await screen.findByText("FIGURES_30_all")).toBeTruthy();
    expect(screen.queryByText("company_dashboard.error")).toBeNull();
  });

  it.each([
    [{ status: 403 }, "company_dashboard.admins_only"],
    [{ status: 403, code: "feature_not_in_plan" }, "company_dashboard.not_in_plan"],
  ])("explains a refusal without offering a retry", async (failure, message) => {
    get.mockRejectedValue(failure);
    show();

    expect(await screen.findByText(message)).toBeTruthy();
    await waitFor(() => expect(get).toHaveBeenCalledTimes(1));
    expect(screen.queryByRole("button", { name: "project_dashboard.retry" })).toBeNull();
  });
});
