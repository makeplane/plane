/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { SelectField } from "@makeplane/propel/components/select-field";
// components
import { SettingsControlItem } from "@/components/settings/control-item";
// helpers
import {
  DEFAULT_PLATFORM_TEMPLATE,
  getPlatformTemplateOptions,
  getStoredPlatformTemplate,
  savePlatformTemplate,
} from "@/helpers/platform-template";
import type { TPlatformTemplateId } from "@/helpers/platform-template";

const TEMPLATE_OPTIONS = getPlatformTemplateOptions();

export type TPlatformTemplateSwitcherOption = {
  title: string;
  description: string;
};

/**
 * Picks the UI kit template for the whole platform. The choice is stored in this browser and applied
 * immediately; the root layout re-applies it on every load.
 */
export function PlatformTemplateSwitcher(props: { option: TPlatformTemplateSwitcherOption }) {
  const { option } = props;
  // states
  const [template, setTemplate] = useState<TPlatformTemplateId>(DEFAULT_PLATFORM_TEMPLATE);

  // Read the saved choice after mount, so the server and first client render agree.
  useEffect(() => {
    setTemplate(getStoredPlatformTemplate());
  }, []);

  return (
    <SettingsControlItem
      title={option.title}
      description={option.description}
      control={
        <SelectField<string>
          aria-label={option.title}
          size="md"
          width="fit"
          value={template}
          onValueChange={(value) => {
            const next = TEMPLATE_OPTIONS.find((item) => item.id === value);
            if (!next) return;
            savePlatformTemplate(next.id);
            setTemplate(next.id);
          }}
          options={TEMPLATE_OPTIONS.map((item) => ({ value: item.id, label: item.label }))}
        />
      }
    />
  );
}
