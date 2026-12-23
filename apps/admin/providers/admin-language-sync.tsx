/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { i18nInstance, initPromise } from "@plane/i18n";

import { useAdminLanguage } from "@/hooks/use-admin-language";

/**
 * Applies the admin language to the whole page: shared components (dialogs, toasts, password rules)
 * translate through `@plane/i18n`, whose language listener also sets `<html lang>` and `dir`.
 *
 * It changes the language through the i18next instance on purpose. The public `setLanguage` helper
 * also saves the choice under the web app's storage key, and both apps share an origin in production.
 */
export function AdminLanguageSync() {
  const { language } = useAdminLanguage();

  useEffect(() => {
    void initPromise.then(() => i18nInstance.changeLanguage(language));
  }, [language]);

  return null;
}
