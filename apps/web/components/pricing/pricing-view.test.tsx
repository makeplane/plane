/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { SWRConfig } from "swr";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const service = vi.hoisted(() => ({ publicPricing: vi.fn(), publicPlanQuote: vi.fn() }));

vi.mock("@plane/services", () => ({
  BillingService: service,
  BILLING_PUBLIC_PRICING: "pricing",
  BILLING_PUBLIC_QUOTE: (...args: unknown[]) => ["public-quote", ...args],
}));
vi.mock("@/components/common/logo-spinner", () => ({ LogoSpinner: () => null }));
vi.mock("@makeplane/propel/components/button", () => ({
  Button: ({ label, disabled, onClick }: { label: string; disabled?: boolean; onClick?: () => void }) => (
    <button type="button" disabled={disabled} onClick={onClick}>
      {label}
    </button>
  ),
}));

import { PRICING_CART_KEY, readCart } from "@/helpers/pricing-cart";
import { PricingView } from "./pricing-view";

const plan = (code: string, name: string) => ({
  code,
  name,
  access_level: code,
  description: "",
  features: [],
  currency: "TOMAN",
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
});

const row = (code: string, name: string, basic: boolean, pro: boolean, limit: number | null = null) => ({
  code,
  name,
  description: "",
  category: "general",
  unit_label: "پروژه",
  values: { basic: { enabled: basic, limit: null }, pro: { enabled: pro, limit } },
});

const catalogue = {
  plans: [plan("basic", "پایه"), plan("pro", "حرفه‌ای")],
  comparison: [row("cycles", "دوره‌ها", true, true), row("projects", "پروژه‌ها", false, true, 5)],
};

const openPage = () =>
  render(
    <SWRConfig value={{ provider: () => new Map(), shouldRetryOnError: false }}>
      <MemoryRouter>
        <PricingView />
      </MemoryRouter>
    </SWRConfig>
  );

describe("public pricing page", () => {
  beforeEach(() => {
    window.localStorage.clear();
    service.publicPricing.mockResolvedValue(catalogue);
    service.publicPlanQuote.mockImplementation((code: string, { seats, months }: { seats: number; months: number }) => {
      const gross = (1000 + seats * 100) * months;
      const percent = months === 6 ? 10 : 0;
      return Promise.resolve({
        plan_code: code,
        months,
        discount_percent: percent,
        base_price_toman: 1000 * months,
        extra_seats: seats,
        extra_seats_total_toman: seats * 100 * months,
        term_discount_toman: (gross * percent) / 100,
        total_toman: gross - (gross * percent) / 100,
      });
    });
  });
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("shows what differs between plans first and keeps the rest folded away", async () => {
    openPage();

    const table = await screen.findByRole("table");
    expect(within(table).getByText("پروژه‌ها")).toBeTruthy();
    expect(within(table).getByText("تا ۵ پروژه")).toBeTruthy();
    expect(within(table).queryByText("دوره‌ها")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /امکان مشترک/ }));
    expect(within(table).getByText("دوره‌ها")).toBeTruthy();
  });

  it("lists every feature outright while there is only one plan to look at", async () => {
    service.publicPricing.mockResolvedValue({ plans: [plan("pro", "حرفه‌ای")], comparison: catalogue.comparison });
    openPage();

    const table = await screen.findByRole("table");
    expect(within(table).getByText("دوره‌ها")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /امکان مشترک/ })).toBeNull();
  });

  it("works the cost out on the server and keeps the chosen plan in the cart", async () => {
    openPage();

    fireEvent.click((await screen.findAllByRole("button", { name: "محاسبهٔ هزینه" }))[1]);
    fireEvent.click(screen.getByRole("button", { name: "افزایش صندلی" }));
    expect(await screen.findByText("۱٬۲۰۰ تومان")).toBeTruthy();
    expect(service.publicPlanQuote).toHaveBeenCalledWith("pro", { months: 1, seats: 2 });

    fireEvent.click(screen.getByRole("button", { name: "افزودن به سبد خرید" }));
    expect(readCart()).toEqual({ planCode: "pro", seats: 2, months: 1 });

    const cart = screen.getByRole("region", { name: "سبد خرید" });
    expect(within(cart).getByText(/حرفه‌ای/)).toBeTruthy();
    expect(within(cart).getByRole("link", { name: "ثبت‌نام و تکمیل خرید" }).getAttribute("href")).toBe("/sign-up");

    fireEvent.click(within(cart).getByRole("button", { name: "حذف از سبد" }));
    expect(readCart()).toBeNull();
    expect(screen.queryByRole("region", { name: "سبد خرید" })).toBeNull();
  });

  it("prices the chosen number of months with its discount and keeps it in the cart", async () => {
    openPage();

    fireEvent.click(await screen.findByRole("button", { name: /^۶ ماهه/ }));
    // (1,000 + 1 seat) for six months is 6,600, less 10%
    expect(await screen.findByText("۵٬۹۴۰ تومان")).toBeTruthy();
    expect(screen.getByText("تخفیف خرید ۶ ماهه (۱۰٪)")).toBeTruthy();
    expect(service.publicPlanQuote).toHaveBeenCalledWith("basic", { months: 6, seats: 1 });

    fireEvent.click(screen.getByRole("button", { name: "افزودن به سبد خرید" }));
    expect(readCart()).toEqual({ planCode: "basic", seats: 1, months: 6 });
    expect(within(screen.getByRole("region", { name: "سبد خرید" })).getByText(/۶ ماهه/)).toBeTruthy();
  });

  it("offers no choice of months for a plan sold by one month only", async () => {
    service.publicPricing.mockResolvedValue({
      plans: [{ ...plan("pro", "حرفه‌ای"), terms: [{ months: 1, discount_percent: 0 }] }],
      comparison: catalogue.comparison,
    });
    openPage();

    await screen.findByRole("table");
    expect(screen.queryByRole("group", { name: "مدت خرید" })).toBeNull();
  });

  it("ignores a cart for a plan that is no longer sold", async () => {
    window.localStorage.setItem(PRICING_CART_KEY, JSON.stringify({ planCode: "gone", seats: 2, months: 1 }));
    openPage();

    await screen.findByRole("table");
    expect(screen.queryByRole("region", { name: "سبد خرید" })).toBeNull();
  });

  it("says why when the page is not available", async () => {
    service.publicPricing.mockRejectedValue({ error: "صفحهٔ قیمت‌ها در دسترس نیست." });
    openPage();

    expect(await screen.findByText("صفحهٔ قیمت‌ها در دسترس نیست.")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("says so when nothing is on sale", async () => {
    service.publicPricing.mockResolvedValue({ plans: [], comparison: [] });
    openPage();

    expect(await screen.findByText("فعلاً پلنی برای فروش نیست.")).toBeTruthy();
  });
});
