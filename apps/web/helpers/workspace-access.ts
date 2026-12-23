/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/** Window event sent when an API request is refused because the workspace is locked. */
export const WORKSPACE_LOCKED_EVENT = "projia:workspace-locked";

type TErrorWithResponse = {
  response?: { status?: number; data?: { error_code?: string } };
};

/** Whether an API error is the lockout refusal: HTTP 403 with error_code workspace_locked. */
export const isWorkspaceLockedError = (error: unknown): boolean => {
  const response = (error as TErrorWithResponse | undefined)?.response;
  return response?.status === 403 && response?.data?.error_code === "workspace_locked";
};

/** Tells the access hooks to read the workspace status again, so the lockout page replaces the pages. */
export const announceWorkspaceLocked = (): void => {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event(WORKSPACE_LOCKED_EVENT));
};
