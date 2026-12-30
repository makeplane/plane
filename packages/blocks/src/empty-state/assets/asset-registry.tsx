/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React, { Suspense } from "react";
import type {
  CompactAssetType,
  DetailedAssetType,
  HorizontalStackAssetType,
  IllustrationAssetType,
  VerticalStackAssetType,
} from "./asset-types";

type IllustrationComponent = React.ComponentType<{ className?: string }>;

/**
 * Wraps a named-export illustration module in a `React.lazy` boundary.
 *
 * Each illustration is heavy (full inline SVG markup), and the registries below reference ~50 of
 * them. Importing the registry statically would pull every illustration into whichever chunk an
 * empty-state component lands in, even though a given empty state renders exactly one. Lazily
 * importing each illustration keeps them in their own on-demand chunks so only the rendered asset
 * is fetched. The `loader` specifier MUST stay a string literal so the bundler can code-split it.
 *
 * `width` and `height` are the illustration's own svg size. An empty svg of that size, with the same
 * class, holds its place while it loads or if it fails, so the text below doesn't move.
 */
const lazyIllustration = (
  loader: () => Promise<Record<string, IllustrationComponent>>,
  exportName: string,
  width: number,
  height: number
): IllustrationComponent => {
  const Placeholder: IllustrationComponent = ({ className }) => (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} className={className} aria-hidden="true" />
  );

  const LazyIllustration = React.lazy(async () => {
    let module: Record<string, IllustrationComponent>;
    try {
      module = await loader();
    } catch (error) {
      console.error(`[EmptyState] Illustration "${exportName}" failed to load its chunk.`, error);
      return { default: Placeholder };
    }
    const Illustration = module?.[exportName];
    // A missing module or export means the illustration chunk resolved to nothing (stale deploy,
    // blocked request). These assets are purely decorative, so degrade to the empty placeholder rather
    // than letting React.lazy reject and tear down the empty state — and the page — around it.
    if (!Illustration) {
      console.error(`[EmptyState] Illustration "${exportName}" failed to resolve from its chunk.`);
      return { default: Placeholder };
    }
    return { default: Illustration };
  });

  return function IllustrationWithPlaceholder({ className }) {
    return (
      <Suspense fallback={<Placeholder className={className} />}>
        <LazyIllustration className={className} />
      </Suspense>
    );
  };
};

// Horizontal Stack Asset Registry
export const HORIZONTAL_STACK_ASSETS: Record<HorizontalStackAssetType, IllustrationComponent> = {
  activity: lazyIllustration(
    () => import("./horizontal-stack/activity"),
    "ActivityHorizontalStackIllustration",
    72,
    81
  ),
  archive: lazyIllustration(() => import("./horizontal-stack/archive"), "ArchiveHorizontalStackIllustration", 72, 81),
  comment: lazyIllustration(() => import("./horizontal-stack/comment"), "CommentHorizontalStackIllustration", 72, 81),
  customer: lazyIllustration(
    () => import("./horizontal-stack/customer"),
    "CustomerHorizontalStackIllustration",
    81,
    91
  ),
  epic: lazyIllustration(() => import("./horizontal-stack/epic"), "EpicHorizontalStackIllustration", 81, 92),
  estimate: lazyIllustration(
    () => import("./horizontal-stack/estimate"),
    "EstimateHorizontalStackIllustration",
    81,
    92
  ),
  export: lazyIllustration(() => import("./horizontal-stack/export"), "ExportHorizontalStackIllustration", 71, 80),
  intake: lazyIllustration(() => import("./horizontal-stack/intake"), "IntakeHorizontalStackIllustration", 71, 80),
  label: lazyIllustration(() => import("./horizontal-stack/label"), "LabelHorizontalStackIllustration", 81, 92),
  link: lazyIllustration(() => import("./horizontal-stack/link"), "LinkHorizontalStackIllustration", 51, 58),
  members: lazyIllustration(() => import("./horizontal-stack/members"), "MembersHorizontalStackIllustration", 71, 80),
  note: lazyIllustration(() => import("./horizontal-stack/note"), "NoteHorizontalStackIllustration", 51, 58),
  page: lazyIllustration(() => import("./horizontal-stack/page"), "PageHorizontalStackIllustration", 71, 80),
  priority: lazyIllustration(
    () => import("./horizontal-stack/priority"),
    "PriorityHorizontalStackIllustration",
    71,
    80
  ),
  project: lazyIllustration(() => import("./horizontal-stack/project"), "ProjectHorizontalStackIllustration", 102, 115),
  "search-compact": lazyIllustration(
    () => import("./horizontal-stack/search"),
    "SearchHorizontalStackIllustration",
    72,
    81
  ),
  settings: lazyIllustration(
    () => import("./horizontal-stack/settings"),
    "SettingsHorizontalStackIllustration",
    71,
    80
  ),
  script: lazyIllustration(() => import("./horizontal-stack/script"), "ScriptHorizontalStackIllustration", 72, 81),
  state: lazyIllustration(() => import("./horizontal-stack/state"), "StateHorizontalStackIllustration", 72, 81),
  "state-square": lazyIllustration(
    () => import("./horizontal-stack/state-square"),
    "StateSquareHorizontalStackIllustration",
    70,
    79
  ),
  template: lazyIllustration(
    () => import("./horizontal-stack/template"),
    "TemplateHorizontalStackIllustration",
    81,
    92
  ),
  token: lazyIllustration(() => import("./horizontal-stack/token"), "TokenHorizontalStackIllustration", 81, 92),
  unknown: lazyIllustration(() => import("./horizontal-stack/unknown"), "UnknownHorizontalStackIllustration", 71, 80),
  update: lazyIllustration(() => import("./horizontal-stack/update"), "UpdateHorizontalStackIllustration", 72, 81),
  webhook: lazyIllustration(() => import("./horizontal-stack/webhook"), "WebhookHorizontalStackIllustration", 81, 91),
  "work-item": lazyIllustration(
    () => import("./horizontal-stack/work-item"),
    "WorkItemHorizontalStackIllustration",
    71,
    80
  ),
  worklog: lazyIllustration(() => import("./horizontal-stack/worklog"), "WorklogHorizontalStackIllustration", 81, 91),
  workflow: lazyIllustration(
    () => import("./horizontal-stack/workflow"),
    "WorkflowHorizontalStackIllustration",
    72,
    81
  ),
  "group-syncing": lazyIllustration(
    () => import("./horizontal-stack/group-syncing"),
    "GroupSyncingHorizontalStackIllustration",
    69,
    78
  ),
  "runner-scripts": lazyIllustration(
    () => import("./horizontal-stack/runner-scripts"),
    "RunnerScriptsHorizontalStackIllustration",
    72,
    80
  ),
  "runner-functions": lazyIllustration(
    () => import("./horizontal-stack/runner-functions"),
    "RunnerFunctionsHorizontalStackIllustration",
    72,
    80
  ),
  "custom-properties": lazyIllustration(
    () => import("./horizontal-stack/custom-properties"),
    "CustomPropertiesHorizontalStackIllustration",
    72,
    81
  ),
  "ai-skills": lazyIllustration(
    () => import("./horizontal-stack/ai-skills"),
    "AiSkillsHorizontalStackIllustration",
    72,
    81
  ),
  "ai-agents": lazyIllustration(
    () => import("./horizontal-stack/ai-agents"),
    "AiAgentsHorizontalStackIllustration",
    72,
    81
  ),
  memory: lazyIllustration(() => import("./horizontal-stack/memory"), "MemoryHorizontalStackIllustration", 72, 81),
  widget: lazyIllustration(() => import("./horizontal-stack/widget"), "WidgetHorizontalStackIllustration", 72, 81),
};

// Vertical Stack Asset Registry
export const VERTICAL_STACK_ASSETS: Record<VerticalStackAssetType, IllustrationComponent> = {
  archive: lazyIllustration(() => import("./vertical-stack/archive"), "ArchiveVerticalStackIllustration", 161, 176),
  "archived-cycle": lazyIllustration(
    () => import("./vertical-stack/archived-cycle"),
    "ArchivedCycleVerticalStackIllustration",
    161,
    174
  ),
  "archived-module": lazyIllustration(
    () => import("./vertical-stack/archived-module"),
    "ArchivedModuleVerticalStackIllustration",
    161,
    182
  ),
  "archived-work-item": lazyIllustration(
    () => import("./vertical-stack/archived-work-item"),
    "ArchivedWorkItemVerticalStackIllustration",
    161,
    176
  ),
  changelog: lazyIllustration(
    () => import("./vertical-stack/changelog"),
    "ChangelogVerticalStackIllustration",
    162,
    172
  ),
  customer: lazyIllustration(() => import("./vertical-stack/customer"), "CustomerVerticalStackIllustration", 162, 171),
  cycle: lazyIllustration(() => import("./vertical-stack/cycle"), "CycleVerticalStackIllustration", 160, 165),
  dashboard: lazyIllustration(
    () => import("./vertical-stack/dashboard"),
    "DashboardVerticalStackIllustration",
    160,
    164
  ),
  draft: lazyIllustration(() => import("./vertical-stack/draft"), "DraftVerticalStackIllustration", 162, 175),
  epic: lazyIllustration(() => import("./vertical-stack/epic"), "EpicVerticalStackIllustration", 162, 166),
  "error-404": lazyIllustration(
    () => import("./vertical-stack/404-error"),
    "Error404VerticalStackIllustration",
    161,
    173
  ),
  inbox: lazyIllustration(() => import("./vertical-stack/inbox"), "InboxVerticalStackIllustration", 151, 167),
  initiative: lazyIllustration(
    () => import("./vertical-stack/initiative"),
    "InitiativeVerticalStackIllustration",
    162,
    171
  ),
  "invalid-link": lazyIllustration(
    () => import("./vertical-stack/invalid-link"),
    "InvalidLinkVerticalStackIllustration",
    161,
    151
  ),
  milestone: lazyIllustration(
    () => import("./vertical-stack/milestone"),
    "MilestoneVerticalStackIllustration",
    155,
    164
  ),
  module: lazyIllustration(() => import("./vertical-stack/module"), "ModuleVerticalStackIllustration", 162, 168),
  "no-access": lazyIllustration(
    () => import("./vertical-stack/no-access"),
    "NoAccessVerticalStackIllustration",
    161,
    169
  ),
  page: lazyIllustration(() => import("./vertical-stack/page"), "PageVerticalStackIllustration", 162, 177),
  property: lazyIllustration(() => import("./vertical-stack/property"), "PropertyVerticalStackIllustration", 161, 169),
  project: lazyIllustration(() => import("./vertical-stack/project"), "ProjectVerticalStackIllustration", 160, 143),
  "server-error": lazyIllustration(
    () => import("./vertical-stack/server-error"),
    "ServerErrorVerticalStackIllustration",
    162,
    184
  ),
  stickies: lazyIllustration(() => import("./vertical-stack/stickies"), "StickiesVerticalStackIllustration", 160, 186),
  teamspace: lazyIllustration(
    () => import("./vertical-stack/teamspace"),
    "TeamspaceVerticalStackIllustration",
    162,
    188
  ),
  view: lazyIllustration(() => import("./vertical-stack/view"), "ViewVerticalStackIllustration", 162, 163),
  "work-item": lazyIllustration(
    () => import("./vertical-stack/work-item"),
    "WorkItemVerticalStackIllustration",
    162,
    180
  ),
  workflow: lazyIllustration(() => import("./vertical-stack/workflow"), "WorkflowVerticalStackIllustration", 227, 240),
};

// Illustration Asset Registry
export const ILLUSTRATION_ASSETS: Record<IllustrationAssetType, IllustrationComponent> = {
  inbox: lazyIllustration(() => import("./illustration/inbox"), "InboxIllustration", 100, 92),
  search: lazyIllustration(() => import("./illustration/search"), "SearchIllustration", 161, 168),
};

// Helper functions to get assets
export const getCompactAsset = (assetKey: CompactAssetType, className?: string): React.ReactNode => {
  const AssetComponent =
    HORIZONTAL_STACK_ASSETS[assetKey as HorizontalStackAssetType] ||
    ILLUSTRATION_ASSETS[assetKey as IllustrationAssetType];

  if (!AssetComponent) {
    console.warn(`Asset "${assetKey}" not found in compact asset registry`);
    return null;
  }

  return <AssetComponent className={className} />;
};

export const getDetailedAsset = (assetKey: DetailedAssetType, className?: string): React.ReactNode => {
  const AssetComponent =
    VERTICAL_STACK_ASSETS[assetKey as VerticalStackAssetType] || ILLUSTRATION_ASSETS[assetKey as IllustrationAssetType];

  if (!AssetComponent) {
    console.warn(`Asset "${assetKey}" not found in detailed asset registry`);
    return null;
  }

  return <AssetComponent className={className} />;
};
