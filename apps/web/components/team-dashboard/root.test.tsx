/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { SWRConfig } from "swr";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const retrieve = vi.hoisted(() => vi.fn());
const picked = vi.hoisted(() => ({ from: new Date(2026, 0, 1), to: new Date(2026, 11, 1) }));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/store/user", () => ({ useUserProfile: () => ({ data: { calendar_system: "gregorian" } }) }));
vi.mock("@plane/blocks/property-select", () => ({
  DateRangeSelect: ({ onChange }: { onChange: (range: { from: Date; to: Date }) => void }) => (
    <button type="button" onClick={() => onChange(picked)}>
      pick
    </button>
  ),
}));
vi.mock("./service", () => ({
  TeamDashboardService: class {
    retrieve = retrieve;
  },
}));
vi.mock("./view", () => ({ TeamDashboardView: () => <div>VIEW</div> }));

import { TeamDashboardRoot } from "./root";

const show = () =>
  render(
    <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
      <TeamDashboardRoot workspaceSlug="acme" />
    </SWRConfig>
  );

describe("TeamDashboardRoot", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 11, 10, 12));
    retrieve.mockReset();
    retrieve.mockResolvedValue({});
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("asks for the last 30 days first, then the preset picked", async () => {
    show();
    await screen.findByText("VIEW");
    expect(retrieve).toHaveBeenLastCalledWith("acme", { from: "2026-11-11", to: "2026-12-10" });

    fireEvent.click(screen.getByRole("button", { name: "team_dashboard.days_90" }));
    await screen.findByText("VIEW");
    expect(retrieve).toHaveBeenLastCalledWith("acme", { from: "2026-09-12", to: "2026-12-10" });
  });

  it("shortens a picked range to the 366 days the server accepts", async () => {
    picked.from = new Date(2024, 0, 1);
    picked.to = new Date(2026, 11, 1);
    show();
    await screen.findByText("VIEW");

    fireEvent.click(screen.getByRole("button", { name: "pick" }));
    await screen.findByText("VIEW");

    expect(retrieve).toHaveBeenLastCalledWith("acme", { from: "2025-12-01", to: "2026-12-01" });
  });

  it.each([
    [{ status: 403 }, "team_dashboard.admins_only"],
    [{ status: 403, code: "feature_not_in_plan" }, "team_dashboard.not_in_plan"],
  ])("explains a refusal", async (failure, message) => {
    retrieve.mockRejectedValue(failure);
    show();

    expect(await screen.findByText(message)).toBeTruthy();
  });

  it("offers to try again when loading fails", async () => {
    retrieve.mockRejectedValue({ status: 500 });
    show();

    expect(await screen.findByText("team_dashboard.error")).toBeTruthy();
    expect(screen.getByRole("button", { name: "project_dashboard.retry" })).toBeTruthy();
  });
});
