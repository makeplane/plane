/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { TMemberHourlyRates } from "@/services/member-rate.service";

vi.mock("./helper", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./helper")>()),
  useRateCurrencyLabel: () => (currency: string) => currency,
}));

import { MemberRateCell } from "./cell";

const data = {
  member_ids: ["m1"],
  can_edit: true,
  multi_currency: true,
  rates: [
    { id: "a", member_id: "m1", amount: "10.00", currency: "USD", effective_from: "2026-01-01" },
    { id: "b", member_id: "m1", amount: "30000000.00", currency: "IRR", effective_from: "2026-01-01" },
  ],
} as unknown as TMemberHourlyRates;

describe("MemberRateCell with several currencies", () => {
  it("shows the rate in force in every currency", () => {
    render(<MemberRateCell data={data} memberId="m1" isSuspended={false} onOpen={() => undefined} />);

    expect(screen.getByText("30,000,000 IRR")).toBeTruthy();
    expect(screen.getByText("10 USD")).toBeTruthy();
  });
});
