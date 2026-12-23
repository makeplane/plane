/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { SWRConfig } from "swr";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BillingService } from "@plane/services";
import BillingPlansPage from "../app/(all)/(dashboard)/billing/plans/page";

// jsdom has no PointerEvent, which the switch constructs on click
vi.stubGlobal("PointerEvent", window.MouseEvent);
// nor ResizeObserver, which the description field sizes itself with
vi.stubGlobal(
  "ResizeObserver",
  class {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
);

// nor element animations, which the dialog's scroll area asks about
Object.assign(Element.prototype, { getAnimations: () => [] });

const plan = {
  id: "plan-1",
  code: "pro",
  name: "Pro",
  description: "",
  features: [],
  access_level: "pro",
  currency: "IRT",
  is_active: true,
  included_seats: 0,
  min_seats: 1,
  max_seats: 100,
  monthly_price_toman: 1000,
  yearly_price_toman: 0,
  per_seat_price_toman: 1000,
  sms_prices: {},
  sort_order: 0,
};

// is_active false means the system default is on
const flag = (code: string, limit_type = "boolean", is_active = true) => ({
  id: code,
  code,
  name: code,
  description: "",
  category: "general",
  is_active,
  is_public: true,
  limit_type,
  unit_label: null,
});

const flags = [
  flag("granted"),
  flag("untouched"),
  flag("by_default", "boolean", false),
  flag("projects", "number"),
  flag("cycles"),
  flag("views"),
  flag("home_tabs"),
];

const grant = (code: string, is_enabled: boolean, limit_value: number | null = null) => ({
  feature_flag_code: code,
  is_enabled,
  limit_value,
});

const openPlan = async () => {
  render(
    <SWRConfig value={{ provider: () => new Map() }}>
      <MemoryRouter>
        <BillingPlansPage />
      </MemoryRouter>
    </SWRConfig>
  );
  fireEvent.click(await screen.findByRole("button", { name: /تنظیمات|Settings/ }));
  const dialog = within(await screen.findByRole("dialog"));
  // the stored grants have arrived
  await waitFor(() => expect(toggle(dialog, "granted").getAttribute("aria-checked")).toBe("true"));
  return dialog;
};

const PLANNING = /^(برنامه‌ریزی|Planning)$/;
type TDialog = ReturnType<typeof within>;
const toggle = (dialog: TDialog, name: string | RegExp) => dialog.getByRole("switch", { name });
const isOn = (dialog: TDialog, name: string | RegExp) => toggle(dialog, name).getAttribute("aria-checked");
const limitField = (dialog: TDialog) => dialog.getByRole("spinbutton", { name: /^projects / });
const save = (dialog: TDialog) => fireEvent.click(dialog.getByRole("button", { name: /^(ذخیره|Save)$/ }));

describe("feature flags in the plan settings", () => {
  let update: ReturnType<typeof vi.spyOn>;
  let updatePlan: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    vi.spyOn(BillingService, "plans").mockResolvedValue({ results: [plan] } as never);
    vi.spyOn(BillingService, "terms").mockResolvedValue({ terms: [] });
    vi.spyOn(BillingService, "featureFlags").mockResolvedValue({ results: flags } as never);
    vi.spyOn(BillingService, "planFeatureFlags").mockResolvedValue({
      results: [grant("granted", true), grant("untouched", true)],
    } as never);
    updatePlan = vi.spyOn(BillingService, "updatePlan").mockResolvedValue({} as never);
    update = vi.spyOn(BillingService, "updatePlanFeatureFlags").mockResolvedValue({ grants: [] } as never);
  });
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("keeps a switch where it was put and saves that flag only", async () => {
    const dialog = await openPlan();
    fireEvent.click(toggle(dialog, "granted"));

    expect(isOn(dialog, "granted")).toBe("false");
    save(dialog);
    await waitFor(() =>
      expect(update).toHaveBeenCalledWith("plan-1", [{ feature_flag_code: "granted", is_enabled: false }])
    );
  });

  it("switches off for the plan a flag that only followed the system default", async () => {
    const dialog = await openPlan();
    expect(isOn(dialog, "by_default")).toBe("true");
    fireEvent.click(toggle(dialog, "by_default"));

    expect(isOn(dialog, "by_default")).toBe("false");
    save(dialog);
    await waitFor(() =>
      expect(update).toHaveBeenCalledWith("plan-1", [{ feature_flag_code: "by_default", is_enabled: false }])
    );
  });

  it("takes a limit for a numeric flag and switches it on with it", async () => {
    const dialog = await openPlan();
    fireEvent.change(limitField(dialog), { target: { value: "7" } });

    expect((limitField(dialog) as HTMLInputElement).value).toBe("7");
    expect(isOn(dialog, "projects")).toBe("true");
    save(dialog);
    await waitFor(() =>
      expect(update).toHaveBeenCalledWith("plan-1", [
        { feature_flag_code: "projects", is_enabled: true, limit_value: 7 },
      ])
    );
  });

  it("lets a numeric flag be switched off again", async () => {
    const dialog = await openPlan();
    fireEvent.change(limitField(dialog), { target: { value: "7" } });
    fireEvent.click(toggle(dialog, "projects"));
    save(dialog);

    await waitFor(() =>
      expect(update).toHaveBeenCalledWith("plan-1", [
        { feature_flag_code: "projects", is_enabled: false, limit_value: 7 },
      ])
    );
  });

  it("writes no flag when none was changed", async () => {
    const dialog = await openPlan();
    save(dialog);

    await waitFor(() => expect(updatePlan).toHaveBeenCalled());
    expect(update).not.toHaveBeenCalled();
  });

  it("writes nothing for a switch put back where it was", async () => {
    const dialog = await openPlan();
    fireEvent.click(toggle(dialog, "by_default"));
    fireEvent.click(toggle(dialog, "by_default"));
    save(dialog);

    await waitFor(() => expect(updatePlan).toHaveBeenCalled());
    expect(update).not.toHaveBeenCalled();
  });

  it("switches a whole package and saves each of its flags", async () => {
    const dialog = await openPlan();
    const planning = toggle(dialog, PLANNING);
    fireEvent.click(planning);

    expect(toggle(dialog, PLANNING).getAttribute("aria-checked")).toBe("true");
    save(dialog);
    await waitFor(() =>
      expect(update).toHaveBeenCalledWith("plan-1", [
        { feature_flag_code: "cycles", is_enabled: true },
        { feature_flag_code: "views", is_enabled: true },
      ])
    );
  });

  it("says how much of a package is on, and turns on the rest", async () => {
    vi.spyOn(BillingService, "planFeatureFlags").mockResolvedValue({
      results: [grant("granted", true), grant("cycles", true)],
    } as never);
    const dialog = await openPlan();

    expect(isOn(dialog, PLANNING)).toBe("false");
    expect(dialog.getByText(/۱ از ۲|1 of 2/)).toBeTruthy();
    fireEvent.click(toggle(dialog, PLANNING));
    save(dialog);
    await waitFor(() =>
      expect(update).toHaveBeenCalledWith("plan-1", [{ feature_flag_code: "views", is_enabled: true }])
    );
  });

  it("shows a package's features by name, and no switch for them or for system flags", async () => {
    const dialog = await openPlan();

    expect(dialog.getByText(/cycles.*views/)).toBeTruthy();
    expect(dialog.queryByRole("switch", { name: "cycles" })).toBeNull();
    expect(dialog.queryByText(/home_tabs/)).toBeNull();
  });

  it("forgets changes that were not saved", async () => {
    const dialog = await openPlan();
    fireEvent.click(toggle(dialog, "granted"));
    fireEvent.click(dialog.getByRole("button", { name: /^(انصراف|لغو|Cancel)$/ }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    fireEvent.click(screen.getByRole("button", { name: /تنظیمات|Settings/ }));
    const reopened = within(await screen.findByRole("dialog"));
    expect(isOn(reopened, "granted")).toBe("true");
  });
});
