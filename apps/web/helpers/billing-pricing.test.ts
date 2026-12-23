/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { defaultSeats, effectiveTerm, offersTerm, termLabel } from "./billing-pricing";

const terms = [
  { months: 1, discount_percent: 0 },
  { months: 6, discount_percent: 10 },
];

describe("the terms a plan is sold for", () => {
  it("are the ones the server lists for it", () => {
    expect(offersTerm({ terms }, 6)).toBe(true);
    expect(offersTerm({ terms }, 3)).toBe(false);
  });

  it("fall back to one month for a plan that does not sell the chosen one", () => {
    expect(effectiveTerm({ terms }, 6)).toBe(6);
    expect(effectiveTerm({ terms: [terms[0]] }, 6)).toBe(1);
    expect(effectiveTerm(null, 6)).toBe(6);
  });

  it("are named in Persian", () => {
    expect(termLabel(12)).toBe("۱۲ ماهه");
  });
});

describe("the seat count a checkout starts with", () => {
  it("is what the base price covers, within what the plan sells", () => {
    expect(defaultSeats({ included_seats: 3, min_seats: 1, max_seats: 10 })).toBe(3);
    expect(defaultSeats({ included_seats: 0, min_seats: 1, max_seats: 10 })).toBe(1);
    expect(defaultSeats({ included_seats: 0, min_seats: 4, max_seats: 10 })).toBe(4);
  });
});
