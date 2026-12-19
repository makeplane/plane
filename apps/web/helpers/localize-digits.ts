/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

const PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹";
const ARABIC_INDIC_DIGITS = "٠١٢٣٤٥٦٧٨٩";

/** The ten digits a language writes numbers with, or null where that is the Latin 0-9. */
export const digitsForLanguage = (language: string): string | null => {
  const base = language.toLowerCase().split("-")[0];
  if (base === "fa") return PERSIAN_DIGITS;
  if (base === "ar") return ARABIC_INDIC_DIGITS;
  return null;
};

/** Rewrites the Latin digits of a text in the script of the language. */
export const localizeDigits = (text: string, language: string): string => {
  const digits = digitsForLanguage(language);
  if (!digits) return text;
  return text.replace(/[0-9]/g, (digit) => digits[Number(digit)] as string);
};
