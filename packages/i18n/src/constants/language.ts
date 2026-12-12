/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TLanguage, ILanguageOption } from "../types";

export const FALLBACK_LANGUAGE: TLanguage = "en";

// Only these languages are offered for now. The other locale files stay in src/locales so they can be re-enabled here.
export const SUPPORTED_LANGUAGES: ILanguageOption[] = [
  { label: "English", value: "en" },
  { label: "Français", value: "fr" },
  { label: "Русский", value: "ru" },
  { label: "Türkçe", value: "tr-TR" },
  { label: "简体中文", value: "zh-CN" },
  { label: "فارسی", value: "fa" },
  { label: "العربية", value: "ar" },
];

// Languages written right-to-left. The document direction follows this list.
export const RTL_LANGUAGES: TLanguage[] = ["fa", "ar"];

export const LANGUAGE_STORAGE_KEY = "userLanguage";
