/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Locale } from "date-fns";
import {
  bg,
  cs,
  de,
  enUS,
  es,
  fr,
  id,
  it,
  ja,
  ka,
  ko,
  nl,
  pl,
  ptBR,
  ro,
  ru,
  sk,
  sv,
  tr,
  uk,
  vi,
  zhCN,
  zhTW,
} from "date-fns/locale";

const LANGUAGE_STORAGE_KEY = "userLanguage";

type DateLocaleEntry = {
  bcp47: string;
  dateFns: Locale;
};

const DATE_LOCALE_MAP: Record<string, DateLocaleEntry> = {
  en: { bcp47: "en", dateFns: enUS },
  fr: { bcp47: "fr", dateFns: fr },
  es: { bcp47: "es", dateFns: es },
  ja: { bcp47: "ja", dateFns: ja },
  "zh-cn": { bcp47: "zh-CN", dateFns: zhCN },
  "zh-hans": { bcp47: "zh-CN", dateFns: zhCN },
  zh: { bcp47: "zh-CN", dateFns: zhCN },
  "zh-tw": { bcp47: "zh-TW", dateFns: zhTW },
  "zh-hant": { bcp47: "zh-TW", dateFns: zhTW },
  ru: { bcp47: "ru", dateFns: ru },
  it: { bcp47: "it", dateFns: it },
  cs: { bcp47: "cs", dateFns: cs },
  sk: { bcp47: "sk", dateFns: sk },
  de: { bcp47: "de", dateFns: de },
  // Plane uses "ua" for Ukrainian; BCP 47 and date-fns use "uk".
  ua: { bcp47: "uk", dateFns: uk },
  uk: { bcp47: "uk", dateFns: uk },
  pl: { bcp47: "pl", dateFns: pl },
  ko: { bcp47: "ko", dateFns: ko },
  "pt-br": { bcp47: "pt-BR", dateFns: ptBR },
  pt: { bcp47: "pt-BR", dateFns: ptBR },
  id: { bcp47: "id", dateFns: id },
  ro: { bcp47: "ro", dateFns: ro },
  "vi-vn": { bcp47: "vi-VN", dateFns: vi },
  vi: { bcp47: "vi-VN", dateFns: vi },
  "tr-tr": { bcp47: "tr-TR", dateFns: tr },
  tr: { bcp47: "tr-TR", dateFns: tr },
  "ka-ge": { bcp47: "ka-GE", dateFns: ka },
  ka: { bcp47: "ka-GE", dateFns: ka },
  nl: { bcp47: "nl", dateFns: nl },
  bg: { bcp47: "bg", dateFns: bg },
  sv: { bcp47: "sv", dateFns: sv },
};

const DEFAULT_DATE_LOCALE: DateLocaleEntry = DATE_LOCALE_MAP.en;

function readStoredLanguage(): string | undefined {
  if (typeof window === "undefined") return undefined;
  try {
    return window.localStorage.getItem(LANGUAGE_STORAGE_KEY) || undefined;
  } catch {
    return undefined;
  }
}

/**
 * Resolves the active locale code from an explicit argument, the document's `lang` attribute,
 * or stored user language preference, falling back to `"en"`.
 */
export const resolveDateLocaleCode = (locale?: string): string => {
  const explicit = locale?.trim();
  if (explicit) return explicit;

  if (typeof document !== "undefined") {
    const docLang = document.documentElement?.lang?.trim();
    if (docLang) return docLang;
  }

  const stored = readStoredLanguage()?.trim();
  if (stored) return stored;

  return "en";
};

function resolveDateLocaleEntry(locale?: string): DateLocaleEntry {
  const normalized = resolveDateLocaleCode(locale).replace(/_/g, "-").toLowerCase();
  const exact = DATE_LOCALE_MAP[normalized];
  if (exact) return exact;

  const base = normalized.split("-")[0];
  return (base ? DATE_LOCALE_MAP[base] : undefined) ?? DEFAULT_DATE_LOCALE;
}

/**
 * Returns the `date-fns` `Locale` corresponding to the given or active Plane language code.
 */
export const getDateFnsLocale = (locale?: string): Locale => resolveDateLocaleEntry(locale).dateFns;

/**
 * Returns a canonical BCP 47 language tag safe for `Intl.DateTimeFormat`.
 */
export const toBcp47DateLocale = (locale?: string): string => resolveDateLocaleEntry(locale).bcp47;

/**
 * Returns true when the resolved locale maps to the default English (`enUS`) locale.
 */
export const isEnglishDateLocale = (locale?: string): boolean => resolveDateLocaleEntry(locale).dateFns === enUS;

/**
 * Returns a localized standalone month name for a 0-based month index (`0` = January .. `11` = December).
 */
export const getLocalizedMonthName = (
  monthIndex: number,
  style: "long" | "short" = "long",
  locale?: string
): string => {
  const normalizedMonth = ((monthIndex % 12) + 12) % 12;
  const referenceDate = new Date(2024, normalizedMonth, 1);
  return new Intl.DateTimeFormat(toBcp47DateLocale(locale), { month: style }).format(referenceDate);
};

/**
 * Returns a localized weekday name for a 0-based day index (`0` = Sunday .. `6` = Saturday).
 */
export const getLocalizedWeekdayName = (
  dayIndex: number,
  style: "long" | "short" = "short",
  locale?: string
): string => {
  const normalizedDay = ((dayIndex % 7) + 7) % 7;
  // 2024-01-07 is a Sunday.
  const referenceDate = new Date(2024, 0, 7 + normalizedDay);
  return new Intl.DateTimeFormat(toBcp47DateLocale(locale), { weekday: style }).format(referenceDate);
};

/**
 * Formats a month and year header (e.g. `"December 2026"`, `"dicembre 2026"`, `"2026年12月"`).
 */
export const formatLocalizedMonthYear = (date: Date, locale?: string): string =>
  new Intl.DateTimeFormat(toBcp47DateLocale(locale), { month: "long", year: "numeric" }).format(date);
