/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import assert from "node:assert/strict";
import { afterEach, describe, test } from "node:test";
import {
  calculateTimeAgo,
  formatDateRange,
  renderFormattedDate,
  renderFormattedDateWithoutYear,
  renderFormattedPayloadDate,
  renderFormattedTime,
} from "./datetime";
import {
  formatLocalizedMonthYear,
  getDateFnsLocale,
  getLocalizedMonthName,
  getLocalizedWeekdayName,
  isEnglishDateLocale,
  resolveDateLocaleCode,
  toBcp47DateLocale,
} from "./datetime-locale";

const originalDocument = globalThis.document;
const originalWindow = globalThis.window;

const ALL_PLANE_LOCALES = [
  "en",
  "fr",
  "es",
  "ja",
  "zh-CN",
  "zh-TW",
  "ru",
  "it",
  "cs",
  "sk",
  "de",
  "ua",
  "pl",
  "ko",
  "pt-BR",
  "id",
  "ro",
  "vi-VN",
  "tr-TR",
  "ka-ge",
  "nl",
  "bg",
  "sv",
] as const;

function setMockDocumentLang(lang: string | undefined) {
  if (lang === undefined) {
    Object.defineProperty(globalThis, "document", {
      value: originalDocument,
      configurable: true,
      writable: true,
    });
    return;
  }
  Object.defineProperty(globalThis, "document", {
    value: { documentElement: { lang } },
    configurable: true,
    writable: true,
  });
}

function setMockStoredLanguage(lang: string | undefined) {
  if (lang === undefined) {
    Object.defineProperty(globalThis, "window", {
      value: originalWindow,
      configurable: true,
      writable: true,
    });
    return;
  }
  Object.defineProperty(globalThis, "window", {
    value: {
      localStorage: {
        getItem: (key: string) => (key === "userLanguage" ? lang : null),
      },
    },
    configurable: true,
    writable: true,
  });
}

afterEach(() => {
  setMockDocumentLang(undefined);
  setMockStoredLanguage(undefined);
});

describe("localized datetime formatting (#8581)", () => {
  test("renderFormattedDate preserves English default and localizes via active document lang", () => {
    assert.equal(renderFormattedDate("2026-12-28"), "Dec 28, 2026");
    assert.equal(renderFormattedDate("2024-01-01"), "Jan 01, 2024");

    setMockDocumentLang("it");
    assert.equal(renderFormattedDate("2026-12-28"), "28 dic 2026");

    setMockDocumentLang("zh-CN");
    assert.equal(renderFormattedDate("2026-12-28"), "2026-12-28");

    setMockDocumentLang("ja");
    assert.equal(renderFormattedDate("2026-12-28"), "2026/12/28");

    setMockDocumentLang("de");
    assert.equal(renderFormattedDate("2026-12-28"), "28. Dez. 2026");

    setMockDocumentLang("fr");
    assert.equal(renderFormattedDate("2026-12-28"), "28 déc. 2026");

    setMockDocumentLang("ua");
    assert.equal(renderFormattedDate("2026-12-28"), "28 груд. 2026 р.");
  });

  test("renderFormattedDate applies active or explicit locale to custom format tokens", () => {
    setMockDocumentLang("it");
    assert.equal(renderFormattedDate("2026-12-28", "MMM"), "dic");
    assert.equal(renderFormattedDate("2026-12-28", "dd/MM/yyyy"), "28/12/2026");
    // Explicit locale argument takes precedence over document.documentElement.lang.
    assert.equal(renderFormattedDate("2026-12-28", undefined, "zh-CN"), "2026-12-28");
    assert.equal(renderFormattedDate("2026-12-28", "MMM", "fr"), "déc.");
  });

  test("falls back to stored language preference and handles unknown locales safely", () => {
    setMockDocumentLang("");
    setMockStoredLanguage("de");
    assert.equal(resolveDateLocaleCode(), "de");
    assert.equal(renderFormattedDate("2026-12-28"), "28. Dez. 2026");

    assert.equal(toBcp47DateLocale("ua"), "uk");
    assert.equal(toBcp47DateLocale("ka-ge"), "ka-GE");
    assert.equal(toBcp47DateLocale("zh_CN"), "zh-CN");
    assert.equal(toBcp47DateLocale("it-IT"), "it");
    assert.equal(toBcp47DateLocale("invalid!!!"), "en");
    assert.equal(isEnglishDateLocale("invalid!!!"), true);
    assert.equal(renderFormattedDate("2026-12-28", undefined, "invalid!!!"), "Dec 28, 2026");
  });

  test("supports all 23 Plane languages without falling back non-English codes to English", () => {
    const englishDate = renderFormattedDate("2026-12-28", undefined, "en");
    for (const code of ALL_PLANE_LOCALES) {
      const formatted = renderFormattedDate("2026-12-28", undefined, code);
      assert.ok(formatted && formatted.length > 0, `expected formatted date for ${code}`);
      if (code !== "en") {
        assert.notEqual(
          getDateFnsLocale(code),
          getDateFnsLocale("en"),
          `expected dedicated date-fns locale for ${code}`
        );
        assert.notEqual(formatted, englishDate, `expected non-English date output for ${code}`);
      }
    }
  });

  test("renderFormattedPayloadDate stays ISO yyyy-MM-dd regardless of active locale", () => {
    setMockDocumentLang("zh-CN");
    assert.equal(renderFormattedPayloadDate("2026-12-28"), "2026-12-28");
    setMockDocumentLang("it");
    assert.equal(renderFormattedPayloadDate("2026-12-28"), "2026-12-28");
  });

  test("renderFormattedDateWithoutYear localizes non-English dates while preserving English default", () => {
    assert.equal(renderFormattedDateWithoutYear("2024-01-01"), "Jan 01");

    setMockDocumentLang("it");
    assert.equal(renderFormattedDateWithoutYear("2026-12-28"), "28 dic");

    setMockDocumentLang("zh-CN");
    assert.equal(renderFormattedDateWithoutYear("2026-12-28"), "12月28日");
  });

  test("renderFormattedTime keeps 24-hour format and localizes 12-hour period markers", () => {
    assert.equal(renderFormattedTime("2026-12-28T13:30:00", "24-hour", "zh-CN"), "13:30");
    assert.equal(renderFormattedTime("2026-12-28T13:30:00", "12-hour", "en"), "01:30 PM");
    const zh12 = renderFormattedTime("2026-12-28T13:30:00", "12-hour", "zh-CN");
    assert.doesNotMatch(zh12, /PM/);
  });

  test("calculateTimeAgo uses the active locale", () => {
    const twoDaysAgo = new Date(Date.now() - 2 * 24 * 60 * 60 * 1000);
    setMockDocumentLang("it");
    const itRelative = calculateTimeAgo(twoDaysAgo);
    assert.doesNotMatch(itRelative, /\bago\b/i);
    assert.match(itRelative, /fa/i);

    const frRelative = calculateTimeAgo(twoDaysAgo, "fr");
    assert.doesNotMatch(frRelative, /\bago\b/i);
  });

  test("formatDateRange preserves English format and localizes non-English ranges", () => {
    assert.equal(formatDateRange(new Date(2025, 0, 24), new Date(2025, 0, 28)), "Jan 24 - 28, 2025");
    assert.equal(formatDateRange(new Date(2025, 0, 24), new Date(2025, 1, 6)), "Jan 24 - Feb 06, 2025");
    assert.equal(formatDateRange(new Date(2024, 11, 28), new Date(2025, 0, 4)), "Dec 28, 2024 - Jan 04, 2025");

    setMockDocumentLang("it");
    const itRange = formatDateRange(new Date(2026, 11, 10), new Date(2026, 11, 28));
    assert.match(itRange, /dic/i);
    assert.doesNotMatch(itRange, /Dec/);

    // Single-ended and inverted ranges never throw.
    assert.equal(formatDateRange(new Date(2026, 11, 28), null, "it"), "28 dic 2026");
    const inverted = formatDateRange(new Date(2026, 11, 28), new Date(2026, 11, 10), "it");
    assert.match(inverted, /dic/i);
  });

  test("calendar month, weekday, and month-year helpers localize across languages", () => {
    assert.equal(getLocalizedMonthName(11, "long", "en"), "December");
    assert.equal(getLocalizedMonthName(11, "short", "en"), "Dec");
    assert.equal(getLocalizedMonthName(11, "long", "it"), "dicembre");
    assert.equal(getLocalizedMonthName(11, "short", "it"), "dic");
    assert.equal(getLocalizedMonthName(11, "long", "zh-CN"), "十二月");
    assert.equal(getLocalizedMonthName(11, "short", "zh-CN"), "12月");
    assert.equal(getLocalizedMonthName(11, "long", "ua"), "грудень");

    assert.equal(getLocalizedWeekdayName(0, "short", "en"), "Sun");
    assert.equal(getLocalizedWeekdayName(1, "short", "en"), "Mon");
    assert.equal(getLocalizedWeekdayName(0, "short", "it"), "dom");
    assert.equal(getLocalizedWeekdayName(1, "short", "it"), "lun");
    assert.equal(getLocalizedWeekdayName(0, "short", "zh-CN"), "周日");
    assert.equal(getLocalizedWeekdayName(1, "short", "ja"), "月");

    assert.equal(formatLocalizedMonthYear(new Date(2026, 11, 1), "en"), "December 2026");
    assert.equal(formatLocalizedMonthYear(new Date(2026, 11, 1), "it"), "dicembre 2026");
    assert.equal(formatLocalizedMonthYear(new Date(2026, 11, 1), "zh-CN"), "2026年12月");
    assert.equal(formatLocalizedMonthYear(new Date(2026, 11, 1), "ja"), "2026年12月");
  });
});
