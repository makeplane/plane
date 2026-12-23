/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { anyPlanOffersYearly, effectiveCycle, offersCycle } from "./billing-pricing";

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
