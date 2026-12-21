import type { IconGlyph } from "@makeplane/propel/components/icon";
import {
  AnalyticsOutline,
  BuildingOutline,
  CyclesOutline,
  ExportOutline,
  MembersOutline,
  WebhooksOutline,
} from "@makeplane/propel/icons";
import type { ISvgIcons } from "@plane/blocks/icons";
import type { TWorkspaceSettingsTabs } from "@plane/types";

export const WORKSPACE_SETTINGS_ICONS: Record<TWorkspaceSettingsTabs, IconGlyph | React.FC<ISvgIcons>> = {
  general: BuildingOutline,
  members: MembersOutline,
  export: ExportOutline,
  webhooks: WebhooksOutline,
  roles: MembersOutline,
  recurring: CyclesOutline,
  mee: AnalyticsOutline,
};
