/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TBillingCycle, TPublicPlan } from "@plane/types";

type TPricedPlan = Pick<TPublicPlan, "yearly_price_toman">;

/** Mirrors `Plan.offers_cycle`: a zero yearly price means the plan is not sold yearly, not that it is free. */
export const offersCycle = (plan: TPricedPlan, cycle: TBillingCycle): boolean =>
  cycle !== "yearly" || plan.yearly_price_toman > 0;

/** The cycle a plan is shown and ordered with while the switch says `cycle`. */
export const effectiveCycle = (plan: TPricedPlan | null, cycle: TBillingCycle): TBillingCycle =>
  plan && !offersCycle(plan, cycle) ? "monthly" : cycle;

export const anyPlanOffersYearly = (plans: TPricedPlan[]): boolean => plans.some((plan) => offersCycle(plan, "yearly"));

type TSeatedPlan = Pick<
  TPublicPlan,
  | "monthly_price_toman"
  | "yearly_price_toman"
  | "per_seat_price_toman"
  | "per_seat_price_yearly_toman"
  | "included_seats"
  | "min_seats"
  | "max_seats"
>;

/** The seat count a checkout starts with: what the base price covers, within what the plan sells. */
export const defaultSeats = (plan: Pick<TPublicPlan, "included_seats" | "min_seats" | "max_seats">): number =>
  Math.max(plan.min_seats, Math.min(plan.max_seats, plan.included_seats));

/** Whole percent saved by paying a year at once rather than twelve months, for this many seats. */
export const yearlyDiscountPercent = (plan: TSeatedPlan, seats: number): number => {
  if (!offersCycle(plan, "yearly")) return 0;
  const extraSeats = Math.max(0, seats - plan.included_seats);
  const twelveMonths = 12 * (plan.monthly_price_toman + plan.per_seat_price_toman * extraSeats);
  if (twelveMonths <= 0) return 0;
  const year = plan.yearly_price_toman + plan.per_seat_price_yearly_toman * extraSeats;
  return Math.max(0, Math.round((1 - year / twelveMonths) * 100));
};

/** The discount moves one way as seats grow, so the best one is at an end of the seat range. */
export const maxYearlyDiscountPercent = (plans: TSeatedPlan[]): number =>
  Math.max(
    0,
    ...plans.flatMap((plan) => [
      yearlyDiscountPercent(plan, defaultSeats(plan)),
      yearlyDiscountPercent(plan, plan.max_seats),
    ])
  );
