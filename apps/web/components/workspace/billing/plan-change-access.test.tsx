/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { SWRConfig } from "swr";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const plan = vi.hoisted(() => ({
  code: "pro",
  name: "Pro",
  access_level: "pro",
  description: "",
  features: [],
  monthly_price_toman: 1000,
  yearly_price_toman: 10000,
  terms: [{ months: 1, discount_percent: 0 }],
  per_seat_price_toman: 0,
  included_seats: 1,
  min_seats: 1,
  max_seats: 10,
}));
const service = vi.hoisted(() => ({
  publicPlans: vi.fn(),
  planQuote: vi.fn(),
  workspaceEntitlement: vi.fn(),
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

import BillingPage from "../../../app/(all)/billing/page";

const PAY = "پرداخت و اتصال به درگاه بانکی";
const APPLY_FREE = "اعمال پلن رایگان";
const REFUSED = "فقط مدیر ورک‌اسپیس یا مدیر پروژه می‌تواند پلن این ورک‌اسپیس را تغییر دهد.";

const openPage = (url: string) =>
  render(
    <SWRConfig value={{ provider: () => new Map() }}>
      <MemoryRouter initialEntries={[url]}>
        <BillingPage />
      </MemoryRouter>
    </SWRConfig>
  );

const entitlementOf = (canChangePlan: boolean) => ({
  can_change_plan: canChangePlan,
  plan: null,
  workspace: { id: "w", name: "Acme", slug: "acme" },
});

const button = (name: string) => screen.getByRole<HTMLButtonElement>("button", { name });

describe("who may change the workspace plan on the billing page", () => {
  beforeEach(() => {
    service.publicPlans.mockResolvedValue({ results: [plan] });
    service.planQuote.mockResolvedValue({ extra_seats: 0, base_price_toman: 1000, total_toman: 1000 });
  });
  afterEach(cleanup);

  it("lets an admin or manager pay", async () => {
    service.workspaceEntitlement.mockResolvedValue(entitlementOf(true));
    openPage("/billing?workspace=acme");
    await screen.findByText("Acme");

    expect(button(PAY).disabled).toBe(false);
    expect(screen.queryByText(REFUSED)).toBeNull();
  });

  it("tells anyone else why they cannot pay", async () => {
    service.workspaceEntitlement.mockResolvedValue(entitlementOf(false));
    openPage("/billing?workspace=acme");
    await screen.findByText(REFUSED);

    expect(button(PAY).disabled).toBe(true);
  });

  it("does not let anyone else move the workspace to the free plan", async () => {
    service.publicPlans.mockResolvedValue({
      results: [{ ...plan, code: "free", access_level: "free", monthly_price_toman: 0 }],
    });
    service.workspaceEntitlement.mockResolvedValue(entitlementOf(false));
    openPage("/billing?workspace=acme");
    await screen.findByText(REFUSED);

    expect(button(APPLY_FREE).disabled).toBe(true);
  });

  it("keeps checkout closed until the server has answered", async () => {
    service.workspaceEntitlement.mockReturnValue(new Promise(() => {}));
    openPage("/billing?workspace=acme");

    expect((await screen.findByRole<HTMLButtonElement>("button", { name: PAY })).disabled).toBe(true);
  });

  it("leaves a purchase without a workspace open", async () => {
    openPage("/billing");

    expect((await screen.findByRole<HTMLButtonElement>("button", { name: PAY })).disabled).toBe(false);
  });
});
