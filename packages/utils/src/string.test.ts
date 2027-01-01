/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { checkURLValidity } from "./string";

const tld = (length: number) => "a".repeat(length);

describe("checkURLValidity", () => {
  it("accepts the shortest and longest TLDs the pattern allows", () => {
    expect(checkURLValidity(`https://example.${tld(2)}`)).toBe(true);
    expect(checkURLValidity(`https://example.${tld(7)}`)).toBe(true);
    expect(checkURLValidity(`https://example.${tld(24)}`)).toBe(true);
  });

  it("rejects TLDs just outside the supported range", () => {
    expect(checkURLValidity(`https://example.${tld(1)}`)).toBe(false);
    expect(checkURLValidity(`https://example.${tld(25)}`)).toBe(false);
  });

  it("accepts real long TLDs such as .technology and .company", () => {
    expect(checkURLValidity("https://img.example.technology/cover.png")).toBe(true);
    expect(checkURLValidity("https://cdn.example.company")).toBe(true);
  });

  it("keeps the URLs that already passed passing", () => {
    expect(checkURLValidity("https://example.com")).toBe(true);
    expect(checkURLValidity("example.com")).toBe(true);
    expect(checkURLValidity("https://sub.domain.co.in/path/to/file.png")).toBe(true);
    expect(checkURLValidity("http://192.168.1.1:8080/a/b?x=1#frag")).toBe(true);
  });

  it("still rejects input that is not a URL", () => {
    expect(checkURLValidity("")).toBe(false);
    expect(checkURLValidity("example")).toBe(false);
    expect(checkURLValidity("https://example.com/path with space")).toBe(false);
  });
});
