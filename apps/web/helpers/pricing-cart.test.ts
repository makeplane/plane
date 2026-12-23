/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { beforeEach, describe, expect, it } from "vitest";
import type { TPublicPlan } from "@plane/types";
import { PRICING_CART_KEY, clearCart, fitCart, readCart, saveCart } from "./pricing-cart";

const plan = (overrides: Partial<TPublicPlan> = {}): TPublicPlan => ({
  access_level: "pro",
  code: "pro",
  currency: "TOMAN",
  description: "",
  features: [],
  included_seats: 0,
  max_seats: 10,
  min_seats: 2,
  monthly_price_toman: 100,
  name: "Pro",
  per_seat_price_toman: 10,
  per_seat_price_yearly_toman: 100,
  terms: [
    { months: 1, discount_percent: 0 },
    { months: 6, discount_percent: 10 },
  ],
  yearly_price_toman: 1000,
  ...overrides,
});

describe("pricing cart", () => {
  beforeEach(() => window.localStorage.clear());

  it("keeps one item, replaced by the next choice", () => {
    saveCart({ planCode: "pro", seats: 3, months: 1 });
    saveCart({ planCode: "biz", seats: 5, months: 6 });

    expect(readCart()).toEqual({ planCode: "biz", seats: 5, months: 6 });
    clearCart();
    expect(readCart()).toBeNull();
  });

  it.each([
    "not json",
    "null",
    "[]",
    '{"planCode":1,"seats":2,"months":1}',
    '{"planCode":"pro","seats":1.5,"months":1}',
    '{"planCode":"pro","seats":2,"months":0}',
    // saved before terms existed: the term is not guessed
    '{"planCode":"pro","seats":2,"cycle":"yearly"}',
  ])("treats a broken stored cart as no cart: %s", (stored) => {
    window.localStorage.setItem(PRICING_CART_KEY, stored);

    expect(readCart()).toBeNull();
  });

  it("fits the cart to what the plan sells today", () => {
    expect(fitCart({ planCode: "pro", seats: 50, months: 6 }, [plan()])).toEqual({
      planCode: "pro",
      seats: 10,
      months: 6,
    });
    expect(fitCart({ planCode: "pro", seats: 1, months: 9 }, [plan()])).toEqual({
      planCode: "pro",
      seats: 2,
      months: 1,
    });
  });

  it("drops a cart whose plan is no longer sold", () => {
    expect(fitCart({ planCode: "gone", seats: 3, months: 1 }, [plan()])).toBeNull();
    expect(fitCart(null, [plan()])).toBeNull();
  });
});
