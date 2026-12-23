/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { featureRefusalMessage } from "./feature-refusal";

const refusal = (method: string, data: object = { code: "feature_not_in_plan", error: "not in plan" }) => ({
  config: { method },
  response: { status: 403, data },
});

describe("featureRefusalMessage", () => {
  it("gives the server's message for a refused write", () => {
    expect(featureRefusalMessage(refusal("post"))).toBe("not in plan");
  });

  it("stays quiet for a refused read, which the page shows itself", () => {
    expect(featureRefusalMessage(refusal("get"))).toBeNull();
  });

  it("ignores other refusals and failures without a response", () => {
    expect(featureRefusalMessage(refusal("post", { error: "no rights" }))).toBeNull();
    expect(featureRefusalMessage(new Error("offline"))).toBeNull();
  });
});
