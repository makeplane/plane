/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
// components
import { LanguageSwitcher, PlatformTemplateSwitcher } from "@/components/appearance";

/**
 * Template and display language controls on the workspace settings page.
 * Both are per-user preferences; they reuse the same controls as the profile preferences page.
 */
export const WorkspacePlatformPreferences = observer(function WorkspacePlatformPreferences() {
  // translation
  const { t } = useTranslation();

  return (
    <div className="flex flex-col gap-y-1 border-b border-subtle pb-6">
      <PlatformTemplateSwitcher
        option={{
          title: t("templates"),
          description: "Choose the UI kit template used across the platform.",
        }}
      />
      <LanguageSwitcher
        option={{
          title: t("language"),
          description: t("language_setting"),
        }}
      />
    </div>
  );
});
