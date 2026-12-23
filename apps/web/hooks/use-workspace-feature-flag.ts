/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
// plane imports
import { BILLING_WORKSPACE_FEATURE_FLAGS, BillingService } from "@plane/services";

/**
 * Whether a capability is open to the workspace. Mirrors the server gate: the plan first, else the
 * system default; a flag the server does not list is not gated. False until the answer is in.
 */
export const useWorkspaceFeatureFlag = (workspaceSlug: string | undefined) => {
  const { data } = useSWR(workspaceSlug ? BILLING_WORKSPACE_FEATURE_FLAGS(workspaceSlug) : null, () =>
    BillingService.workspaceFeatureFlags(workspaceSlug as string)
  );

  return (code: string) => {
    if (!data) return false;
    const flag = data.results.find((row) => row.code === code);
    return !flag || (flag.has_access && flag.is_enabled);
  };
};
