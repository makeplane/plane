/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
// components
import { LanguageSwitcher } from "@/components/appearance";

/**
 * The display language control on the workspace settings page. It is a per-user preference and
 * reuses the same control as the profile preferences page.
 */
export const WorkspacePlatformPreferences = observer(function WorkspacePlatformPreferences() {
  // translation
  const { t } = useTranslation();

  return (
    <div className="flex flex-col gap-y-1 border-b border-subtle pb-6">
      <LanguageSwitcher
        option={{
          title: t("language"),
          description: t("language_setting"),
        }}
      />
    </div>
  );
});
