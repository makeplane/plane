/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// local imports
import type { EUserProjectRoles } from ".";
import type { EUserWorkspaceRoles } from "./workspace";

export type TProfileSettingsTabs = "general" | "preferences" | "notifications" | "security" | "api-tokens";

export type TWorkspaceSettingsTabs =
  | "general"
  | "members"
  | "access"
  | "billing-and-plans"
  | "ai-usage"
  | "export"
  | "webhooks"
  | "workflow";
export type TWorkspaceSettingsItem = {
  key: TWorkspaceSettingsTabs;
  i18n_label: string;
  href: string;
  access: EUserWorkspaceRoles[];
  highlight: (pathname: string, baseUrl: string) => boolean;
};

export type TProjectSettingsTabs =
  | "general"
  | "members"
  | "features_settings"
  | "features_modules"
  | "features_time_tracking"
  | "states"
  | "labels"
  | "estimates"
  | "automations";
export type TProjectSettingsItem = {
  key: TProjectSettingsTabs;
  i18n_label: string;
  href: string;
  access: EUserProjectRoles[];
  highlight: (pathname: string, baseUrl: string) => boolean;
};

export type TWorkflowSettingKey = "state_rollup" | "auto_close" | "blocked_gate";

/** One workflow automation as the instance admin sees it: the instance default and where it comes from. */
export type TWorkflowSettingDefault = {
  key: TWorkflowSettingKey;
  configurable: boolean;
  value: unknown;
  source: "instance" | "default";
};
