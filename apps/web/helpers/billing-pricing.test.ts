/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import {
  anyPlanOffersYearly,
  effectiveCycle,
  maxYearlyDiscountPercent,
  offersCycle,
  yearlyDiscountPercent,
} from "./billing-pricing";

const monthlyOnly = { yearly_price_toman: 0 };
const both = { yearly_price_toman: 10_000_000 };

describe("billing cycles a plan sells", () => {
  it("always sells monthly", () => {
    expect(offersCycle(monthlyOnly, "monthly")).toBe(true);
  });

  it("does not sell yearly without a yearly price", () => {
    expect(offersCycle(monthlyOnly, "yearly")).toBe(false);
    expect(offersCycle(both, "yearly")).toBe(true);
  });

  it("falls back to monthly for a plan that has no yearly price", () => {
    expect(effectiveCycle(monthlyOnly, "yearly")).toBe("monthly");
    expect(effectiveCycle(both, "yearly")).toBe("yearly");
    expect(effectiveCycle(null, "yearly")).toBe("yearly");
  });

  it("shows the yearly switch only when some plan sells it", () => {
    expect(anyPlanOffersYearly([monthlyOnly])).toBe(false);
    expect(anyPlanOffersYearly([monthlyOnly, both])).toBe(true);
  });
});

describe("what paying by the year saves", () => {
  // 1,000,000 a month against 10,000,000 a year, a yearly seat is twelve months less 20%
  const plan = {
    monthly_price_toman: 1_000_000,
    yearly_price_toman: 10_000_000,
    per_seat_price_toman: 1_000_000,
    per_seat_price_yearly_toman: 9_600_000,
    included_seats: 1,
    max_seats: 10,
  };

  it("is worked out from the prices and the seats bought", () => {
    expect(yearlyDiscountPercent(plan, 1)).toBe(17);
    expect(yearlyDiscountPercent(plan, 10)).toBe(20);
  });

  it("is nothing when yearly is not sold or costs more", () => {
    expect(yearlyDiscountPercent({ ...plan, yearly_price_toman: 0 }, 1)).toBe(0);
    expect(yearlyDiscountPercent({ ...plan, yearly_price_toman: 13_000_000 }, 1)).toBe(0);
  });

  it("is advertised as the best any plan reaches", () => {
    expect(maxYearlyDiscountPercent([plan])).toBe(20);
    expect(maxYearlyDiscountPercent([{ ...plan, yearly_price_toman: 0 }])).toBe(0);
  });
});
