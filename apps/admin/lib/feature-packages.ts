/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TFeatureFlag } from "@plane/types";

import type { TAdminMessageKey } from "@/i18n/admin-messages";

// How the plan settings offer the feature flags: one switch per package instead of
// one per flag. A package is only a way of showing them; the server still gates
// each flag on its own. A new flag shows up by itself until it is put in a package.

type TPackage = { key: string; labelKey: TAdminMessageKey; codes: string[] };
type TSection = { key: string; labelKey: TAdminMessageKey; packages: TPackage[] };

export const FEATURE_SECTIONS: TSection[] = [
  {
    key: "project",
    labelKey: "plans.packages.section.project",
    packages: [
      { key: "projects", labelKey: "plans.packages.projects", codes: ["projects"] },
      { key: "structure", labelKey: "plans.packages.structure", codes: ["modules", "module_hierarchy"] },
      { key: "planning", labelKey: "plans.packages.planning", codes: ["cycles", "views", "intake", "project_mindmap"] },
    ],
  },
  {
    key: "time_cost",
    labelKey: "plans.packages.section.time_cost",
    packages: [
      {
        key: "estimates",
        labelKey: "plans.packages.estimates",
        codes: ["estimates", "estimate_time", "multiple_estimates", "estimate_rollup", "estimate_accuracy"],
      },
      { key: "cost", labelKey: "plans.packages.cost", codes: ["estimate_cost", "estimate_spend", "project_currency"] },
      {
        key: "time",
        labelKey: "plans.packages.time",
        codes: ["time_tracking", "running_timer_indicator", "time_allocation"],
      },
      {
        key: "rates",
        labelKey: "plans.packages.rates",
        codes: ["member_hourly_rate", "member_rate_required", "multi_currency_hourly_rate"],
      },
    ],
  },
  {
    key: "tasks",
    labelKey: "plans.packages.section.tasks",
    packages: [
      {
        key: "task_management",
        labelKey: "plans.packages.task_management",
        codes: ["task_blocking", "auto_state_rollup", "work_item_progress", "subtask_card_hierarchy", "work_item_log"],
      },
      {
        key: "documents",
        labelKey: "plans.packages.documents",
        codes: ["pages", "editor_references", "work_item_extra_sections"],
      },
    ],
  },
  {
    key: "reports",
    labelKey: "plans.packages.section.reports",
    packages: [
      {
        key: "reports",
        labelKey: "plans.packages.reports",
        codes: ["analytics", "analytic", "project_dashboard", "project_report", "project_report_work_items"],
      },
      {
        key: "organization",
        labelKey: "plans.packages.organization",
        codes: ["company_dashboard", "company_dashboard_capacity", "company_dashboard_cost", "team_dashboard"],
      },
      {
        key: "access",
        labelKey: "plans.packages.access",
        codes: ["teams", "project_manager_role", "role_access_matrix"],
      },
    ],
  },
  {
    key: "automation",
    labelKey: "plans.packages.section.automation",
    packages: [
      { key: "workflow", labelKey: "plans.packages.workflow", codes: ["workflow_engine", "workflow_settings"] },
      {
        key: "connections",
        labelKey: "plans.packages.connections",
        codes: ["webhooks", "external_notification_channels"],
      },
      { key: "ai", labelKey: "plans.packages.ai", codes: ["ai_features"] },
    ],
  },
];

/** Switches of the product itself; they are set for everyone on the default flags page. */
export const SYSTEM_FLAG_CODES = [
  "design_system",
  "design_system_template",
  "home_tabs",
  "public_pricing",
  "multi_month_billing",
];

/** The catalogue as the plan settings show it: packages with their flags, and the flags no package names. */
export const groupFlags = (flags: TFeatureFlag[]) => {
  const byCode = new Map(flags.map((flag) => [flag.code, flag]));
  const known = new Set([
    ...SYSTEM_FLAG_CODES,
    ...FEATURE_SECTIONS.flatMap((section) => section.packages.flatMap((item) => item.codes)),
  ]);
  const sections = FEATURE_SECTIONS.map(({ key, labelKey, packages }) => ({
    key,
    labelKey,
    packages: packages
      .map((item) => ({
        key: item.key,
        labelKey: item.labelKey,
        members: item.codes.flatMap((code) => byCode.get(code) ?? []),
      }))
      .filter((item) => item.members.length > 0),
  })).filter((section) => section.packages.length > 0);

  return { sections, others: flags.filter((flag) => !known.has(flag.code)) };
};
