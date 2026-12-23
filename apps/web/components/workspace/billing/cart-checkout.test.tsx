/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { SWRConfig } from "swr";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const plans = vi.hoisted(() =>
  ["starter", "pro"].map((code) => ({
    code,
    name: code,
    access_level: code,
    description: "",
    features: [],
    monthly_price_toman: 1000,
    yearly_price_toman: 0,
    per_seat_price_toman: 100,
    per_seat_price_yearly_toman: 0,
    included_seats: 0,
    min_seats: 1,
    max_seats: 10,
    terms: [
      { months: 1, discount_percent: 0 },
      { months: 6, discount_percent: 10 },
    ],
  }))
);
const service = vi.hoisted(() => ({
  publicPlans: vi.fn(),
  planQuote: vi.fn(),
  workspaceEntitlement: vi.fn(),
  createPaymentOrder: vi.fn(),
}));

vi.mock("@plane/services", () => ({
  BillingService: service,
  BILLING_PUBLIC_PLANS: "plans",
  BILLING_PLAN_QUOTE: (...args: unknown[]) => ["quote", ...args],
  BILLING_WORKSPACE_ENTITLEMENT: (slug: string) => ["entitlement", slug],
}));
vi.mock("@/components/common/logo-spinner", () => ({ LogoSpinner: () => null }));
vi.mock("@makeplane/propel/components/button", () => ({
  Button: ({ label, disabled, onClick }: { label: string; disabled?: boolean; onClick?: () => void }) => (
    <button type="button" disabled={disabled} onClick={onClick}>
      {label}
    </button>
  ),
}));

import { readCart, saveCart } from "@/helpers/pricing-cart";
import BillingPage from "../../../app/(all)/billing/page";

const openPage = () =>
  render(
    <SWRConfig value={{ provider: () => new Map() }}>
      <MemoryRouter initialEntries={["/billing?workspace=acme"]}>
        <BillingPage />
      </MemoryRouter>
    </SWRConfig>
  );

describe("checkout from the cart", () => {
  beforeEach(() => {
    window.localStorage.clear();
    // jsdom has no layout, so it has no scrollIntoView either
    Object.defineProperty(window.HTMLElement.prototype, "scrollIntoView", { configurable: true, value: vi.fn() });
    service.publicPlans.mockResolvedValue({ results: plans });
    service.planQuote.mockResolvedValue({ total_toman: 1300 });
    service.workspaceEntitlement.mockResolvedValue({ can_change_plan: true });
    service.createPaymentOrder.mockResolvedValue({ redirect_url: "#gateway" });
  });
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("opens with the plan and seats from the cart and empties it once the order exists", async () => {
    saveCart({ planCode: "pro", seats: 3, months: 6 });
    openPage();

    const pay = await screen.findByRole("button", { name: "پرداخت و اتصال به درگاه بانکی" });
    await vi.waitFor(() => expect((pay as HTMLButtonElement).disabled).toBe(false));
    expect((screen.getByLabelText(/تعداد صندلی/) as HTMLInputElement).value).toBe("3");

    fireEvent.click(pay);
    await vi.waitFor(() => expect(readCart()).toBeNull());
    expect(service.createPaymentOrder).toHaveBeenCalledWith({
      months: 6,
      plan_code: "pro",
      seats: 3,
      workspace_slug: "acme",
    });
  });

  it("starts from the term the workspace already holds, and lets it be changed", async () => {
    service.workspaceEntitlement.mockResolvedValue({
      can_change_plan: true,
      plan: { code: "starter", name: "starter" },
      subscription_months: 6,
    });
    openPage();

    fireEvent.click((await screen.findAllByRole("button", { name: /انتخاب و ادامه خرید|پلن انتخابی شما/ }))[0]);
    await vi.waitFor(() =>
      expect(service.planQuote).toHaveBeenLastCalledWith("starter", { months: 6, seats: 1, workspace_slug: "acme" })
    );

    fireEvent.click(screen.getByRole("button", { name: /^۱ ماهه/ }));
    await vi.waitFor(() =>
      expect(service.planQuote).toHaveBeenLastCalledWith("starter", { months: 1, seats: 1, workspace_slug: "acme" })
    );
  });

  it("keeps the cart when the order cannot be created", async () => {
    saveCart({ planCode: "pro", seats: 3, months: 1 });
    service.createPaymentOrder.mockRejectedValue({ error: "درگاهی فعال نیست." });
    openPage();

    const pay = await screen.findByRole("button", { name: "پرداخت و اتصال به درگاه بانکی" });
    await vi.waitFor(() => expect((pay as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(pay);

    expect(await screen.findByText("درگاهی فعال نیست.")).toBeTruthy();
    expect(readCart()).toEqual({ planCode: "pro", seats: 3, months: 1 });
  });
});
