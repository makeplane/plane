/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { SWRConfig } from "swr";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BillingService } from "@plane/services";
import { RevenueRangeSelect } from "../app/(all)/(dashboard)/billing/components/revenue-range-select";
import BillingFeatureFlagsPage from "../app/(all)/(dashboard)/billing/feature-flags/page";

// jsdom has no PointerEvent, which the switch constructs on click
vi.stubGlobal("PointerEvent", window.MouseEvent);

const flag = (code: string, is_active: boolean) => ({
  id: code,
  code,
  name: code,
  description: "",
  category: "general",
  is_active,
  is_public: true,
  limit_type: "boolean",
  unit_label: null,
});

const show = (ui: React.ReactElement) =>
  render(
    <SWRConfig value={{ provider: () => new Map() }}>
      <MemoryRouter initialEntries={["/plans-access/feature-flags/"]}>{ui}</MemoryRouter>
    </SWRConfig>
  );

describe("revenue range select", () => {
  afterEach(cleanup);

  it("offers four ranges and a custom one, marking the chosen range", () => {
    const onChange = vi.fn();
    show(<RevenueRangeSelect value={{ range: "6m" }} onChange={onChange} />);
    const presets = screen.getAllByRole("button").filter((button) => button.hasAttribute("aria-pressed"));

    expect(presets.map((button) => button.getAttribute("aria-pressed"))).toEqual(["false", "false", "false", "true"]);
    expect(screen.getByText(/بازهٔ دلخواه|Custom range/)).toBeTruthy();

    fireEvent.click(presets[0]);
    expect(onChange).toHaveBeenCalledWith({ range: "week" });
  });
});

describe("default feature flags screen", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("switches on the flags every workspace has by default, and writes the change back", async () => {
    vi.spyOn(BillingService, "featureFlags").mockResolvedValue({
      results: [flag("open_to_all", false), flag("plan_only", true)],
    } as never);
    const update = vi.spyOn(BillingService, "updateFeatureFlag").mockResolvedValue({} as never);

    show(<BillingFeatureFlagsPage />);
    const switches = await screen.findAllByRole("switch");

    expect(switches.map((item) => item.getAttribute("aria-checked"))).toEqual(["true", "false"]);

    fireEvent.click(switches[0]);
    expect(update).toHaveBeenCalledWith("open_to_all", { is_active: true });
  });
});
