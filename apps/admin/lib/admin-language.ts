/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export const ADMIN_LANGUAGE_STORAGE_KEY = "projia-admin-language";
export const ADMIN_LANGUAGES = ["fa", "en"] as const;
export type TAdminLanguage = (typeof ADMIN_LANGUAGES)[number];
export const DEFAULT_ADMIN_LANGUAGE: TAdminLanguage = "fa";

const CHANGE_EVENT = "projia-admin-language-change";

export const isAdminLanguage = (value: unknown): value is TAdminLanguage =>
  typeof value === "string" && (ADMIN_LANGUAGES as readonly string[]).includes(value);

/** Reads the saved choice. Storage can be blocked (private mode, policies), so failures fall back. */
export const readAdminLanguage = (): TAdminLanguage => {
  try {
    const stored = window.localStorage.getItem(ADMIN_LANGUAGE_STORAGE_KEY);
    return isAdminLanguage(stored) ? stored : DEFAULT_ADMIN_LANGUAGE;
  } catch {
    return DEFAULT_ADMIN_LANGUAGE;
  }
};

/** Saves the choice and tells every subscribed component on the page. */
export const writeAdminLanguage = (language: TAdminLanguage): void => {
  try {
    window.localStorage.setItem(ADMIN_LANGUAGE_STORAGE_KEY, language);
  } catch {
    // The page still switches for this visit; it just does not remember the choice.
  }
  window.dispatchEvent(new Event(CHANGE_EVENT));
};

export const subscribeAdminLanguage = (listener: () => void): (() => void) => {
  const onStorage = (event: StorageEvent) => {
    if (event.key === ADMIN_LANGUAGE_STORAGE_KEY) listener();
  };
  window.addEventListener(CHANGE_EVENT, listener);
  window.addEventListener("storage", onStorage);
  return () => {
    window.removeEventListener(CHANGE_EVENT, listener);
    window.removeEventListener("storage", onStorage);
  };
};

export const getAdminDirection = (language: TAdminLanguage): "rtl" | "ltr" => (language === "fa" ? "rtl" : "ltr");

/** Locale used for numbers and dates. */
export const getAdminLocale = (language: TAdminLanguage): string => (language === "fa" ? "fa-IR" : "en-US");
