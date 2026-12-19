/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export const FEATURE_NOT_IN_PLAN_CODE = "feature_not_in_plan";

export type TTeamsErrorCopy = { planRestricted: string; generic: string };

const DEFAULT_COPY: TTeamsErrorCopy = {
  planRestricted: "Teams are not included in this workspace's plan.",
  generic: "Something went wrong. Please try again.",
};

type TApiErrorLike = { response?: { status?: number; data?: { code?: string; error?: string; message?: string } } };

/**
 * Describes an API failure for the Teams pages. A 403 with the feature code means the
 * workspace's plan does not include Teams, so the page says that instead of a generic error.
 */
export const describeTeamsError = (
  error: unknown,
  copy: TTeamsErrorCopy = DEFAULT_COPY
): { isPlanRestricted: boolean; message: string } => {
  const response = (error as TApiErrorLike)?.response;
  if (response?.status === 403 && response.data?.code === FEATURE_NOT_IN_PLAN_CODE) {
    return {
      isPlanRestricted: true,
      message: response.data.message ?? copy.planRestricted,
    };
  }
  return {
    isPlanRestricted: false,
    message: response?.data?.error ?? response?.data?.message ?? copy.generic,
  };
};
