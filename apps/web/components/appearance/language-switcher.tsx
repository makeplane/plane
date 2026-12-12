/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback } from "react";
import { observer } from "mobx-react";
// plane imports
import { SelectField } from "@makeplane/propel/components/select-field";
import { SUPPORTED_LANGUAGES, useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
// components
import { SettingsControlItem } from "@/components/settings/control-item";
// hooks
import { useUserProfile } from "@/hooks/store/user";

export type TLanguageSwitcherOption = {
  title: string;
  description: string;
};

/**
 * Saves the user's display language. The profile store applies it to the UI immediately.
 * Shared by the profile preferences page and the workspace settings page.
 */
export const LanguageSwitcher = observer(function LanguageSwitcher(props: { option: TLanguageSwitcherOption }) {
  const { option } = props;
  // store hooks
  const { data: userProfile, updateUserProfile } = useUserProfile();
  // translation
  const { t } = useTranslation();

  const handleLanguageChange = useCallback(
    async (value: string) => {
      try {
        await updateUserProfile({ language: value });
        setToast({
          title: "Success!",
          message: "Language updated successfully",
          type: "success",
        });
      } catch (_error) {
        setToast({
          title: "Error!",
          message: "Failed to update language",
          type: "error",
        });
      }
    },
    [updateUserProfile]
  );

  return (
    <SettingsControlItem
      title={option.title}
      description={option.description}
      control={
        <SelectField<string>
          aria-label={t("language")}
          size="md"
          width="fit"
          options={SUPPORTED_LANGUAGES}
          value={userProfile?.language ?? null}
          onValueChange={(value) => {
            if (value !== null) void handleLanguageChange(value);
          }}
          placeholder="Select a language"
        />
      }
    />
  );
});
