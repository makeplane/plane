/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { digitsForLanguage, localizeDigits } from "./localize-digits";

describe("digitsForLanguage", () => {
  it("is Persian for Persian and Arabic-Indic for Arabic, and nothing for other languages", () => {
    expect(digitsForLanguage("fa")).toBe("۰۱۲۳۴۵۶۷۸۹");
    expect(digitsForLanguage("fa-IR")).toBe("۰۱۲۳۴۵۶۷۸۹");
    expect(digitsForLanguage("ar")).toBe("٠١٢٣٤٥٦٧٨٩");
    expect(digitsForLanguage("en")).toBeNull();
    expect(digitsForLanguage("")).toBeNull();
  });
});

describe("localizeDigits", () => {
  it("writes every digit in the script of the language", () => {
    expect(localizeDigits("TEST-19 · 100% · 3/45", "fa")).toBe("TEST-۱۹ · ۱۰۰% · ۳/۴۵");
    expect(localizeDigits("0123456789", "ar")).toBe("٠١٢٣٤٥٦٧٨٩");
  });

  it("tells the Persian 4, 5 and 6 from the Arabic ones", () => {
    expect(localizeDigits("456", "fa")).toBe("۴۵۶");
    expect(localizeDigits("456", "ar")).toBe("٤٥٦");
  });

  it("leaves other languages and text without digits alone", () => {
    expect(localizeDigits("TEST-19", "en")).toBe("TEST-19");
    expect(localizeDigits("بدون عدد", "fa")).toBe("بدون عدد");
  });

  it("keeps digits already in the script", () => {
    expect(localizeDigits("۱۲ و 3", "fa")).toBe("۱۲ و ۳");
  });
});
