/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getCSVContent } from "./csv";

describe("getCSVContent", () => {
  it("writes every cell as quoted text", () => {
    expect(getCSVContent([["a,b", 'say "hi"', "=1+1", "Bug - 1", ""]])).toBe(`"a,b","say ""hi""","'=1+1","Bug - 1",""`);
  });

  it.each(["=", "+", "-", "@", "\t", "\r", "\n"])("adds a quote before %j at the start of a cell", (char) => {
    expect(getCSVContent([[`${char}text`]])).toBe(`"'${char}text"`);
  });
});
