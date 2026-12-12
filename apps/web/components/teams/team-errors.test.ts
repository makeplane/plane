/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { describeTeamsError } from "./team-errors";

describe("describeTeamsError", () => {
  it("marks a plan refusal so the page can explain it", () => {
    const error = {
      response: { status: 403, data: { code: "feature_not_in_plan", message: "Not in plan." } },
    };

    expect(describeTeamsError(error)).toEqual({ isPlanRestricted: true, message: "Not in plan." });
  });

  it("does not treat other 403s as a plan refusal", () => {
    const error = { response: { status: 403, data: { error: "Forbidden" } } };

    expect(describeTeamsError(error)).toEqual({ isPlanRestricted: false, message: "Forbidden" });
  });

  it("falls back to a generic message when the failure has no body", () => {
    expect(describeTeamsError(new Error("network"))).toEqual({
      isPlanRestricted: false,
      message: "Something went wrong. Please try again.",
    });
  });
});
