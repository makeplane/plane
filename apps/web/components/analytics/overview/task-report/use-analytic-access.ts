/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
// plane imports
import { BILLING_WORKSPACE_FEATURE_FLAGS, BillingService } from "@plane/services";

/** Catalogue code of the Analytic flag (registered by billing migration 0025). */
export const ANALYTIC_FLAG_CODE = "analytic";

type TAnalyticAccess = {
  /** True until the workspace's feature flags have loaded. */
  isLoading: boolean;
  /** undefined while loading; false when the flag is switched off or the request failed. */
  allowed: boolean | undefined;
};

/**
 * Whether the Analytic page is open to this workspace. Mirrors the server: only active flags are
 * listed, so a missing row means the page is not gated.
 */
export const useAnalyticAccess = (workspaceSlug: string | undefined): TAnalyticAccess => {
  const { data, error, isLoading } = useSWR(workspaceSlug ? BILLING_WORKSPACE_FEATURE_FLAGS(workspaceSlug) : null, () =>
    BillingService.workspaceFeatureFlags(workspaceSlug as string)
  );

  if (error) return { isLoading: false, allowed: false };
  if (!data) return { isLoading, allowed: undefined };

  const flag = data.results.find((row) => row.code === ANALYTIC_FLAG_CODE);
  return { isLoading: false, allowed: !flag || (flag.has_access && flag.is_enabled) };
};
