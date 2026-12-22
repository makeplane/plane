/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

type TErrorWithResponse = {
  config?: { method?: string };
  response?: { status?: number; data?: { code?: string; error?: string } };
};

/**
 * The server's message when a write was refused because the plan lacks the feature, otherwise null.
 * Refused reads are left to the page that made them.
 */
export const featureRefusalMessage = (error: unknown): string | null => {
  const { config, response } = (error ?? {}) as TErrorWithResponse;
  if (response?.status !== 403 || response.data?.code !== "feature_not_in_plan") return null;
  if ((config?.method ?? "get").toLowerCase() === "get") return null;
  return response.data.error ?? null;
};
