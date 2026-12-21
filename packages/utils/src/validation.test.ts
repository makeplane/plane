/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { hasInjectionRiskChars, validateOptionalPersonName, validatePersonName } from "./validation";

describe("validatePersonName", () => {
  it("accepts names with apostrophes", () => {
    expect(validatePersonName("O'Brien")).toBe(true);
    expect(validatePersonName("D'Angelo")).toBe(true);
    expect(validateOptionalPersonName("O'Brien")).toBe(true);
  });

  it("accepts typographic apostrophes from smart punctuation", () => {
    expect(validatePersonName("O\u2019Brien")).toBe(true);
    expect(validateOptionalPersonName("D\u2019Angelo")).toBe(true);
  });

  it("still rejects other injection-risk characters", () => {
    expect(validatePersonName("John<script>")).toBe(
      'Names cannot contain special characters like < > " { } [ ] * ^ ! # %'
    );
    expect(validatePersonName('John"Doe')).toBe('Names cannot contain special characters like < > " { } [ ] * ^ ! # %');
    expect(validatePersonName("O'Brien<script>")).toBe(
      'Names cannot contain special characters like < > " { } [ ] * ^ ! # %'
    );
  });

  it("keeps apostrophes blocked for other validators", () => {
    expect(hasInjectionRiskChars("O'Brien")).toBe(true);
  });
});
