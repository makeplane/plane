/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { SWRConfig } from "swr";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const service = vi.hoisted(() => ({ publicPlans: vi.fn(), workspaceEntitlement: vi.fn() }));

vi.mock("@plane/services", () => ({
  BillingService: service,
  BILLING_PUBLIC_PLANS: "plans",
  BILLING_WORKSPACE_ENTITLEMENT: (slug: string) => ["entitlement", slug],
}));

import { readCart, saveCart } from "@/helpers/pricing-cart";
import { CartBanner } from "./cart-banner";

const plan = {
  code: "pro",
  name: "حرفه‌ای",
  min_seats: 1,
  max_seats: 10,
  yearly_price_toman: 0,
  terms: [{ months: 1, discount_percent: 0 }],
};

const openBanner = () =>
  render(
    <SWRConfig value={{ provider: () => new Map() }}>
      <MemoryRouter initialEntries={["/acme/projects"]}>
        <Routes>
          <Route path="/:workspaceSlug/projects" element={<CartBanner />} />
        </Routes>
      </MemoryRouter>
    </SWRConfig>
  );

describe("cart banner", () => {
  beforeEach(() => {
    window.localStorage.clear();
    service.publicPlans.mockResolvedValue({ results: [plan] });
    service.workspaceEntitlement.mockResolvedValue({ can_change_plan: true });
  });
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("leads the person who may change the plan to a checkout for this workspace", async () => {
    saveCart({ planCode: "pro", seats: 3, months: 1 });
    openBanner();

    const link = await screen.findByRole("link", { name: "تکمیل خرید" });
    expect(link.getAttribute("href")).toBe("/billing?workspace=acme");
    expect(screen.getByText(/حرفه‌ای/).textContent).toContain("۳ صندلی");

    fireEvent.click(screen.getByRole("button", { name: "حذف از سبد" }));
    expect(readCart()).toBeNull();
    expect(screen.queryByRole("link", { name: "تکمیل خرید" })).toBeNull();
  });

  it("stays away from someone who may not buy for the workspace", async () => {
    saveCart({ planCode: "pro", seats: 3, months: 1 });
    service.workspaceEntitlement.mockResolvedValue({ can_change_plan: false });
    openBanner();

    await vi.waitFor(() => expect(service.workspaceEntitlement).toHaveBeenCalled());
    expect(screen.queryByRole("link", { name: "تکمیل خرید" })).toBeNull();
  });

  it("asks the server nothing when there is no cart", () => {
    openBanner();

    expect(service.publicPlans).not.toHaveBeenCalled();
    expect(service.workspaceEntitlement).not.toHaveBeenCalled();
  });
});
