/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { TMemberHourlyRates } from "@/services/member-rate.service";

vi.mock("./helper", () => ({
  currentRates: () => [],
  formatRateAmount: (amount: number) => String(amount),
  useRateCurrencyLabel: () => () => "USD",
}));

import { MemberRateCell } from "./cell";

const data = {
  member_ids: ["m1"],
  rates: [],
  can_edit: true,
} as unknown as TMemberHourlyRates;

describe("MemberRateCell", () => {
  it("caps the placeholder at a max width so the table can shrink", () => {
    const { container } = render(
      <MemberRateCell data={data} memberId="m2" isSuspended={false} onOpen={() => undefined} />
    );

    const box = container.firstElementChild as HTMLElement;
    expect(box.textContent).toBe("—");
    expect(box.className.split(/\s+/)).toContain("max-w-36");
    expect(box.className.split(/\s+/)).not.toContain("w-36");
  });

  it("caps the rate button at a max width and keeps it truncated", () => {
    render(<MemberRateCell data={data} memberId="m1" isSuspended={false} onOpen={() => undefined} />);

    const button = screen.getByRole("button");
    expect(button.className.split(/\s+/)).toContain("max-w-36");
    expect(button.className.split(/\s+/)).toContain("truncate");
    expect(button.className.split(/\s+/)).not.toContain("w-36");
  });
});
