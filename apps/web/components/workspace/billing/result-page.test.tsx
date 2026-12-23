/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { ComponentProps } from "react";
import { SWRConfig } from "swr";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const service = vi.hoisted(() => ({ paymentOrderStatus: vi.fn() }));

vi.mock("@plane/services", () => ({
  BillingService: service,
  BILLING_ORDER_STATUS: (id: string) => ["order", id],
}));
vi.mock("@/components/common/logo-spinner", () => ({ LogoSpinner: () => null }));
vi.mock("@makeplane/propel/components/button", () => ({
  Button: ({ label, onClick }: { label: string; onClick?: () => void }) => (
    <button type="button" onClick={onClick}>
      {label}
    </button>
  ),
}));

import BillingResultPage from "../../../app/(all)/billing/result/[transactionId]/page";

const openResult = () => {
  const props = { params: { transactionId: "t1" } } as ComponentProps<typeof BillingResultPage>;
  return render(
    <SWRConfig value={{ provider: () => new Map() }}>
      <BillingResultPage {...props} />
    </SWRConfig>
  );
};

const order = (status: string, workspaceSlug: string | null) => ({
  status,
  workspace_slug: workspaceSlug,
  amount_toman: 1000,
  gateway_code: "zarinpal",
  seats: 1,
  created_at: "2026-12-23T00:00:00Z",
});

describe("leaving the payment result page", () => {
  const location = { href: "" };

  beforeEach(() => {
    location.href = "";
    vi.stubGlobal("location", location);
  });
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it.each([
    ["paid", "بازگشت به پلن‌ها"],
    ["failed", "تلاش دوباره"],
  ])("goes back to the plans of the same workspace after a %s order", async (status, label) => {
    service.paymentOrderStatus.mockResolvedValue(order(status, "acme"));
    openResult();

    fireEvent.click(await screen.findByRole("button", { name: label }));

    expect(location.href).toBe("/billing?workspace=acme");
  });

  it("goes to the plain plans page for an order without a workspace", async () => {
    service.paymentOrderStatus.mockResolvedValue(order("paid", null));
    openResult();

    fireEvent.click(await screen.findByRole("button", { name: "بازگشت به پلن‌ها" }));

    expect(location.href).toBe("/billing");
  });
});
