/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { SelectField } from "@makeplane/propel/components/select-field";
import { useTranslation } from "@plane/i18n";
import type { CommentSubmitShortcut } from "@plane/types";
// components
import { SettingsControlItem } from "@/components/settings/control-item";
// hooks
import { useUserProfile } from "@/hooks/store/user";
import { usePlatformOS } from "@/hooks/use-platform-os";

export const CommentShortcutSelector = observer(function CommentShortcutSelector() {
  // store hooks
  const {
    data: { comment_submit_shortcut },
    updateUserProfile,
  } = useUserProfile();
  const { platform } = usePlatformOS();
  // translation
  const { t } = useTranslation();
  // derived values
  const modKey = platform === "MacOS" ? "⌘" : "Ctrl";
  const options: { value: CommentSubmitShortcut; label: string }[] = [
    // i18n-ignore: keyboard key name
    { value: "enter", label: "Enter" },
    // i18n-ignore: keyboard key names
    { value: "mod_enter", label: `${modKey} + Enter` },
  ];

  return (
    <SettingsControlItem
      title={t("account_settings.preferences.comment_submit_shortcut.label")}
      description={t("account_settings.preferences.comment_submit_shortcut.description")}
      control={
        <SelectField<CommentSubmitShortcut>
          aria-label={t("account_settings.preferences.comment_submit_shortcut.label")}
          size="md"
          width="fit"
          options={options}
          value={comment_submit_shortcut}
          onValueChange={(value) => {
            if (value !== null) void updateUserProfile({ comment_submit_shortcut: value });
          }}
        />
      }
    />
  );
});
