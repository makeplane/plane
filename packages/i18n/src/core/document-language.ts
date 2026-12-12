/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { RTL_LANGUAGES } from "../constants/language";
import type { TLanguage } from "../types";

export type TDocumentLanguageTarget = Pick<HTMLElement, "lang" | "dir">;

export function isRtlLanguage(lng: string): boolean {
  return RTL_LANGUAGES.includes(lng as TLanguage);
}

/**
 * Writes the locale to the root element, as required by HTML and WCAG:
 * - `lang` tells screen readers, hyphenation and font fallback which language the page is in.
 * - `dir` sets the base text direction (bidi), so layout flows right-to-left for fa and ar.
 *
 * This is the single place that sets both attributes. It runs on every language change,
 * including the initial load, so the two attributes can never disagree.
 */
export function applyDocumentLanguage(
  lng: string,
  root: TDocumentLanguageTarget | undefined = typeof document === "undefined" ? undefined : document.documentElement
): void {
  if (!root) return;
  root.lang = lng;
  root.dir = isRtlLanguage(lng) ? "rtl" : "ltr";
}
