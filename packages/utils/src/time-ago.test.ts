/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { calculateTimeAgo } from "./datetime";

const NOW = new Date("2026-12-19T12:00:00Z");
const threeHoursAgo = new Date(NOW.getTime() - 3 * 3_600_000);

/** The language of the page, which the i18n package writes to the root element on every change. */
const pageLanguage = (lang: string) => vi.stubGlobal("document", { documentElement: { lang } });

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(NOW);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("calculateTimeAgo follows the language of the page, not the calendar", () => {
  it("is in English on an English page, whatever the calendar", () => {
    pageLanguage("en");
    const persian = calculateTimeAgo(threeHoursAgo, "persian");
    const hijri = calculateTimeAgo(threeHoursAgo, "hijri");
    expect(persian).toBe("3 hours ago");
    expect(hijri).toBe("3 hours ago");
  });

  it("is in Persian on a Persian page, also with the Gregorian calendar", () => {
    pageLanguage("fa");
    const text = calculateTimeAgo(threeHoursAgo, "gregorian");
    expect(text).toContain("قبل");
    expect(text).not.toMatch(/ago/);
  });

  it("is in Arabic on an Arabic page", () => {
    pageLanguage("ar");
    expect(calculateTimeAgo(threeHoursAgo, "gregorian")).toContain("منذ");
  });

  it("knows the locales whose code differs from the language tag (ua is Ukrainian, ka-ge Georgian)", () => {
    pageLanguage("ua");
    expect(calculateTimeAgo(threeHoursAgo, "gregorian")).toMatch(/годин/);
    pageLanguage("ka-ge");
    expect(calculateTimeAgo(threeHoursAgo, "gregorian")).toMatch(/[Ⴀ-ჿ]/);
  });

  it("keeps the wording it always had on an English page with the Gregorian calendar", () => {
    pageLanguage("en");
    expect(calculateTimeAgo(threeHoursAgo, "gregorian")).toBe("about 3 hours ago");
  });

  it("falls back to English where there is no page", () => {
    expect(calculateTimeAgo(threeHoursAgo, "gregorian")).toBe("about 3 hours ago");
  });
});
