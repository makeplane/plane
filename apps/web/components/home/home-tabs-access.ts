/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
// plane imports
import { BILLING_WORKSPACE_FEATURE_FLAGS, BillingService } from "@plane/services";

/** Catalogue code of the Home tabs flag (registered by billing migration 0026). */
export const HOME_TABS_FLAG_CODE = "home_tabs";

type TFeatureFlagRow = {
  code: string;
  has_access: boolean;
  is_enabled: boolean;
};

/**
 * Pure decision used by the hook, so the off case can be tested without a network call.
 * Mirrors the server: only active flags are listed, so a missing row means the feature is not gated.
 */
export const isFeatureFlagAllowed = (rows: TFeatureFlagRow[], code: string): boolean => {
  const flag = rows.find((row) => row.code === code);
  return !flag || (flag.has_access && flag.is_enabled);
};

type TFeatureAccess = {
  /** True until the workspace's feature flags have loaded. */
  isLoading: boolean;
  /** undefined while loading; false when the flag is switched off or the request failed. */
  allowed: boolean | undefined;
};

/** Whether a catalogue flag is open to this workspace. */
export const useWorkspaceFeatureAccess = (workspaceSlug: string | undefined, code: string): TFeatureAccess => {
  const { data, error, isLoading } = useSWR(workspaceSlug ? BILLING_WORKSPACE_FEATURE_FLAGS(workspaceSlug) : null, () =>
    BillingService.workspaceFeatureFlags(workspaceSlug as string)
  );

  if (error) return { isLoading: false, allowed: false };
  if (!data) return { isLoading, allowed: undefined };

  return { isLoading: false, allowed: isFeatureFlagAllowed(data.results, code) };
};

/** Whether the Home tabs are open to this workspace. */
/**
 * Whether the sidebar lists "Your work". Its content lives in the "My work" tab of the Home page, so
 * the item is only needed where the workspace has no Home tabs. Hidden while the flags load, so it
 * does not flash.
 */
export const hasYourWorkMenuItem = (homeTabsAllowed: boolean | undefined): boolean => homeTabsAllowed === false;

export const useHomeTabsAccess = (workspaceSlug: string | undefined): TFeatureAccess =>
  useWorkspaceFeatureAccess(workspaceSlug, HOME_TABS_FLAG_CODE);
