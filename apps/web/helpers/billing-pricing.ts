/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TPublicPlan } from "@plane/types";

type TTermedPlan = Pick<TPublicPlan, "terms">;

export const offersTerm = (plan: TTermedPlan, months: number): boolean =>
  plan.terms.some((term) => term.months === months);

/** The term a plan is shown and ordered with while the choice says `months`. */
export const effectiveTerm = (plan: TTermedPlan | null, months: number): number =>
  plan && !offersTerm(plan, months) ? 1 : months;

export const termLabel = (months: number): string => `${new Intl.NumberFormat("fa-IR").format(months)} ماهه`;

/** The seat count a checkout starts with: what the base price covers, within what the plan sells. */
export const defaultSeats = (plan: Pick<TPublicPlan, "included_seats" | "min_seats" | "max_seats">): number =>
  Math.max(plan.min_seats, Math.min(plan.max_seats, plan.included_seats));
