/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { IconGlyph } from "@makeplane/propel/components/icon";
import {
  AiStarFourOutline,
  BillingsOutline,
  BuildingOutline,
  ExportOutline,
  MembersOutline,
  ShieldOutline,
  WebhooksOutline,
} from "@makeplane/propel/icons";
// plane imports
import type { ISvgIcons } from "@plane/blocks/icons";
import type { TWorkspaceSettingsTabs } from "@plane/types";

export const WORKSPACE_SETTINGS_ICONS: Record<TWorkspaceSettingsTabs, IconGlyph | React.FC<ISvgIcons>> = {
  general: BuildingOutline,
  members: MembersOutline,
  access: ShieldOutline,
  export: ExportOutline,
  "billing-and-plans": BillingsOutline,
  "ai-usage": AiStarFourOutline,
  webhooks: WebhooksOutline,
  // no workflow icon yet; reuse the shield until one is designed
  workflow: ShieldOutline,
};
