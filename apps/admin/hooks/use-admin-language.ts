/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useSyncExternalStore } from "react";
import {
  DEFAULT_ADMIN_LANGUAGE,
  getAdminDirection,
  getAdminLocale,
  readAdminLanguage,
  subscribeAdminLanguage,
  writeAdminLanguage,
  type TAdminLanguage,
} from "@/lib/admin-language";
import { translateAdminMessage, type TAdminMessageKey } from "@/i18n/admin-messages";

/**
 * The admin panel language, shared by every component that calls this hook. Changing it in one
 * place updates the rest of the page without a reload.
 */
export function useAdminLanguage() {
  const language = useSyncExternalStore(subscribeAdminLanguage, readAdminLanguage, () => DEFAULT_ADMIN_LANGUAGE);

  const setLanguage = useCallback((next: TAdminLanguage) => writeAdminLanguage(next), []);

  const t = useCallback(
    (key: TAdminMessageKey, values?: Record<string, string | number>) => translateAdminMessage(language, key, values),
    [language]
  );

  return {
    language,
    setLanguage,
    t,
    dir: getAdminDirection(language),
    locale: getAdminLocale(language),
  };
}
