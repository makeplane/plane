/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { SelectField } from "@makeplane/propel/components/select-field";
import { setToast } from "@plane/blocks/toast";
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
  // i18n-ignore: keyboard key name
  const modKey = platform === "MacOS" ? "⌘" : "Ctrl";
  const options: { value: CommentSubmitShortcut; label: string }[] = [
    // i18n-ignore: keyboard key name
    { value: "enter", label: "Enter" },
    // i18n-ignore: keyboard key names
    { value: "mod_enter", label: `${modKey} + Enter` },
  ];

  const handleChange = async (value: CommentSubmitShortcut) => {
    // resolves to undefined when the save fails
    const updatedProfile = await updateUserProfile({ comment_submit_shortcut: value });
    if (!updatedProfile) {
      setToast({
        type: "error",
        title: t("toast.error"),
        message: t("something_went_wrong_please_try_again"),
      });
    }
  };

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
            if (value !== null) void handleChange(value);
          }}
        />
      }
    />
  );
});
