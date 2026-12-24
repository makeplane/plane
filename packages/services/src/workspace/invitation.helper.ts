/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// The API sets these: MAX_INVITES_PER_REQUEST and the "workspace_invite_user" throttle rate.
const MAX_INVITES_PER_REQUEST = 50;
const MAX_INVITE_REQUESTS_PER_HOUR = 30;

/** Message for an invite request refused by a limit; undefined when it failed for another reason. */
export const getInviteLimitMessage = (
  error: unknown,
  t: (key: string, params?: Record<string, unknown>) => string
): string | undefined => {
  const errorCode = (error as { error_code?: number | string } | undefined)?.error_code;
  switch (Number(errorCode)) {
    case 4801: // INVITE_LIMIT_EXCEEDED
      return t("workspace_settings.settings.members.modal.errors.too_many_emails", { limit: MAX_INVITES_PER_REQUEST });
    case 5900: // RATE_LIMIT_EXCEEDED
      return t("workspace_settings.settings.members.modal.errors.too_many_requests", {
        limit: MAX_INVITE_REQUESTS_PER_HOUR,
      });
    default:
      return undefined;
  }
};
