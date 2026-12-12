/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TMemberHourlyRate } from "@/services/member-rate.service";
import { currentRates } from "./helper";

const rate = (id: string, currency: string, effective_from: string) =>
  ({ id, member_id: "m1", amount: "1", currency, effective_from }) as TMemberHourlyRate;

// newest first, as the API answers
const rates = [
  rate("next-year", "USD", "2999-01-01"),
  rate("euro", "EUR", "2026-06-01"),
  rate("dollar", "USD", "2026-02-01"),
  rate("old-dollar", "USD", "2026-01-01"),
  rate("rial", "IRR", "2026-01-01"),
];
const ids = (found: TMemberHourlyRate[]) => found.map((row) => row.id);

describe("currentRates", () => {
  it("gives the rate in force in each currency, in the order currencies are offered", () => {
    expect(ids(currentRates(rates, true))).toEqual(["rial", "dollar", "euro"]);
  });

  it("gives only the newest rate without several currencies", () => {
    expect(ids(currentRates(rates, false))).toEqual(["euro"]);
  });

  it("gives nothing for a member without a started rate", () => {
    expect(currentRates([rate("later", "USD", "2999-01-01")], true)).toEqual([]);
  });
});
