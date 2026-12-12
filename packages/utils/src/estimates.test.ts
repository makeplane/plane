/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { formatEstimateValue } from "./estimates";

describe("formatEstimateValue", () => {
  it("shows a rial cost with the word for rial, the number as stored", () => {
    // the word is isolated, so that a list of values keeps its order in left-to-right text
    expect(formatEstimateValue("1200", { type: "cost", currency: "IRR" })).toBe("1,200 \u2068ریال\u2069");
  });

  it("shows the other currencies by their code", () => {
    expect(formatEstimateValue("5", { type: "cost", currency: "USD" })).toBe("5 USD");
  });
});
