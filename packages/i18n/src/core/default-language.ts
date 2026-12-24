/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { FALLBACK_LANGUAGE, LANGUAGE_STORAGE_KEY, SUPPORTED_LANGUAGES } from "../constants/language";
import type { TLanguage } from "../types";
import { i18nInstance, initPromise } from "./instance";

const isSupported = (lng: string | undefined): lng is TLanguage =>
  SUPPORTED_LANGUAGES.some((language) => language.value === lng);

/**
 * Shows the instance's default language to someone who has not chosen one. It is never written to
 * storage, so a later change of the instance setting reaches the same visitor.
 *
 * `signedOut` drops a stored language first: a visitor without an account has no choice to keep.
 */
export async function applyDefaultLanguage(lng: string | undefined, options?: { signedOut?: boolean }): Promise<void> {
  if (typeof window === "undefined" || !isSupported(lng)) return;
  if (options?.signedOut) localStorage.removeItem(LANGUAGE_STORAGE_KEY);
  else if (localStorage.getItem(LANGUAGE_STORAGE_KEY)) return;
  await initPromise;
  if (i18nInstance.language !== lng) await i18nInstance.changeLanguage(lng);
}

/** After sign-out: forget the account's language and go back to the instance default. */
export async function resetLanguage(defaultLanguage: string | undefined): Promise<void> {
  await applyDefaultLanguage(isSupported(defaultLanguage) ? defaultLanguage : FALLBACK_LANGUAGE, { signedOut: true });
}
