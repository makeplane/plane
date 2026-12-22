/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Button } from "@makeplane/propel/components/button";
import { useAdminLanguage } from "@/hooks/use-admin-language";

/**
 * Switches the admin panel between Persian and English. The button shows the language it will
 * switch to, and the choice is remembered in this browser.
 */
export function AdminLanguageSwitch() {
  const { language, setLanguage, t } = useAdminLanguage();
  const next = language === "fa" ? "en" : "fa";
  const nextLabel = next === "fa" ? t("sidebar.language_fa") : t("sidebar.language_en");

  return (
    <div className="flex w-full shrink-0 items-center px-3 pt-3">
      <Button
        variant="secondary"
        size="sm"
        stretch="auto"
        aria-label={t("sidebar.language_label")}
        label={nextLabel}
        onClick={() => setLanguage(next)}
      />
    </div>
  );
}
