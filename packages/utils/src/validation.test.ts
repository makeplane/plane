/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import {
  validateCompanyName,
  validateDisplayName,
  validateOptionalPersonName,
  validatePersonName,
  validateWorkspaceName,
} from "./validation";

// Vowel signs and accents in these names are combining marks (\p{M}), not letters (\p{L})
const NAMES_WITH_COMBINING_MARKS = [
  ["Hindi", "गोकुल"],
  ["Tamil", "கோகுல்"],
  ["Telugu", "గోకుల్"],
  ["Malayalam", "ഗോകുൽ"],
  ["Punjabi", "ਗੋਕੁਲ"],
  ["Bengali", "গোকুল"],
  ["Thai", "สมชัย"],
  ["decomposed Latin", "Jose\u0301"],
];

describe("names with combining marks", () => {
  it.each(NAMES_WITH_COMBINING_MARKS)("accepts a %s name", (_script, name) => {
    expect(validatePersonName(name)).toBe(true);
    expect(validateOptionalPersonName(name)).toBe(true);
    expect(validateDisplayName(name)).toBe(true);
    expect(validateCompanyName(name)).toBe(true);
    expect(validateWorkspaceName(name)).toBe(true);
  });

  it("accepts a full name with a space", () => {
    expect(validatePersonName("गोकुल कृष्णन")).toBe(true);
  });

  it("still rejects characters that are not part of a name", () => {
    expect(validatePersonName("गोकुल1")).not.toBe(true);
    expect(validatePersonName("गोकुल<script>")).not.toBe(true);
    expect(validateDisplayName("गोकुल कृष्णन")).not.toBe(true);
    expect(validateCompanyName("गोकुल & Co")).not.toBe(true);
    expect(validateWorkspaceName("गोकुल/team")).not.toBe(true);
  });

  it("rejects a company or workspace name made only of combining marks", () => {
    expect(validateCompanyName("\u0301")).not.toBe(true);
    expect(validateWorkspaceName("\u0301")).not.toBe(true);
  });
});
