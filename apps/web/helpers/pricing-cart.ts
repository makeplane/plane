/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TPublicPlan } from "@plane/types";
import { effectiveTerm } from "./billing-pricing";

/** One plan, chosen before signing in. Kept in the browser until a payment order is created. */
export type TPricingCart = { planCode: string; seats: number; months: number };

export const PRICING_CART_KEY = "projia.pricing-cart";

const isCart = (value: unknown): value is TPricingCart => {
  const item = value as TPricingCart | null;
  return typeof item?.planCode === "string" && Number.isInteger(item.seats) && Number.isInteger(item.months)
    ? item.months > 0
    : false;
};

// storage can be absent or refuse access (server render, private windows), so no cart is an answer too
export const readCart = (): TPricingCart | null => {
  try {
    const value: unknown = JSON.parse(window.localStorage.getItem(PRICING_CART_KEY) ?? "null");
    return isCart(value) ? value : null;
  } catch {
    return null;
  }
};

export const saveCart = (item: TPricingCart): void => {
  try {
    window.localStorage.setItem(PRICING_CART_KEY, JSON.stringify(item));
  } catch {
    // nothing to do: the visitor keeps the choice on screen
  }
};

export const clearCart = (): void => {
  try {
    window.localStorage.removeItem(PRICING_CART_KEY);
  } catch {
    // nothing stored, nothing to clear
  }
};

/** The cart as the plan can be bought now, or null when the plan is no longer sold. */
export const fitCart = (item: TPricingCart | null, plans: TPublicPlan[]): TPricingCart | null => {
  const plan = item && plans.find((candidate) => candidate.code === item.planCode);
  if (!item || !plan) return null;
  return {
    planCode: plan.code,
    seats: Math.max(plan.min_seats, Math.min(plan.max_seats, item.seats)),
    months: effectiveTerm(plan, item.months),
  };
};
