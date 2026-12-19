/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { IconGlyph } from "@makeplane/propel/components/icon";
import {
  EstimateOutline,
  LabelsOutline,
  MembersOutline,
  ModuleOutline,
  StateOutline,
  TimeTrackingOutline,
  TriggerOutline,
} from "@makeplane/propel/icons";
// plane imports
import type { ISvgIcons } from "@plane/blocks/icons";
import type { TProjectSettingsTabs } from "@plane/types";
// components
import { SettingIcon } from "@/components/icons/attachment";

export const PROJECT_SETTINGS_ICONS: Record<TProjectSettingsTabs, IconGlyph | React.FC<ISvgIcons>> = {
  general: SettingIcon,
  members: MembersOutline,
  features_settings: SettingIcon,
  features_modules: ModuleOutline,
  features_time_tracking: TimeTrackingOutline,
  states: StateOutline,
  labels: LabelsOutline,
  estimates: EstimateOutline,
  automations: TriggerOutline,
};
