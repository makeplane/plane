/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { describeTeamsError, FEATURE_NOT_IN_PLAN_CODE } from "./team-errors";

describe("describeTeamsError fallback copy", () => {
  it("uses the copy of the page when the server sends no message", () => {
    const copy = { planRestricted: "PLAN", generic: "GENERIC" };
    const restricted = { response: { status: 403, data: { code: FEATURE_NOT_IN_PLAN_CODE } } };
    expect(describeTeamsError(restricted, copy).message).toBe("PLAN");
    expect(describeTeamsError(new Error("network"), copy).message).toBe("GENERIC");
  });

  it("still keeps the message the server sends, whatever the copy", () => {
    const copy = { planRestricted: "PLAN", generic: "GENERIC" };
    const failed = { response: { status: 400, data: { error: "Name is taken" } } };
    expect(describeTeamsError(failed, copy).message).toBe("Name is taken");
  });
});
