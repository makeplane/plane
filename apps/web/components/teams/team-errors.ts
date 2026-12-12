/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export const FEATURE_NOT_IN_PLAN_CODE = "feature_not_in_plan";

type TApiErrorLike = { response?: { status?: number; data?: { code?: string; error?: string; message?: string } } };

/**
 * Describes an API failure for the Teams pages. A 403 with the feature code means the
 * workspace's plan does not include Teams, so the page says that instead of a generic error.
 */
export const describeTeamsError = (error: unknown): { isPlanRestricted: boolean; message: string } => {
  const response = (error as TApiErrorLike)?.response;
  if (response?.status === 403 && response.data?.code === FEATURE_NOT_IN_PLAN_CODE) {
    return {
      isPlanRestricted: true,
      message: response.data.message ?? "Teams are not included in this workspace's plan.",
    };
  }
  return {
    isPlanRestricted: false,
    message: response?.data?.error ?? response?.data?.message ?? "Something went wrong. Please try again.",
  };
};
