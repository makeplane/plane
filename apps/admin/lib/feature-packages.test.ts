/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { FEATURE_SECTIONS, SYSTEM_FLAG_CODES, groupFlags } from "./feature-packages";

const packages = FEATURE_SECTIONS.flatMap((section) => section.packages);
const packaged = packages.flatMap((item) => item.codes);
const flag = (code: string) => ({ code }) as never;

describe("feature packages", () => {
  it("offers fifteen packages in five sections", () => {
    expect(FEATURE_SECTIONS).toHaveLength(5);
    expect(packages).toHaveLength(15);
  });

  it("places each of the 51 flags once, five of them as system flags", () => {
    expect(SYSTEM_FLAG_CODES).toEqual([
      "design_system",
      "design_system_template",
      "home_tabs",
      "public_pricing",
      "multi_month_billing",
    ]);
    expect(packaged).toHaveLength(46);
    expect(new Set([...packaged, ...SYSTEM_FLAG_CODES]).size).toBe(51);
  });

  it("leaves out system flags and keeps a flag it does not know on its own", () => {
    const { sections, others } = groupFlags(["cycles", "home_tabs", "brand_new"].map(flag));

    expect(sections.flatMap((section) => section.packages.map((item) => item.key))).toEqual(["planning"]);
    expect(others.map((item) => item.code)).toEqual(["brand_new"]);
  });
});
