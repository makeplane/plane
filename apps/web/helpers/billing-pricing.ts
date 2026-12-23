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
