/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// The API sets these: MAX_INVITES_PER_REQUEST and the "workspace_invite_user" throttle rate.
const MAX_INVITES_PER_REQUEST = 50;
const MAX_INVITE_REQUESTS_PER_HOUR = 30;

/** Why an invite request was refused; the generic message when the API gives no reason we know. */
export const getInviteErrorMessage = (
  error: unknown,
  t: (key: string, params?: Record<string, unknown>) => string
): string => {
  const errorCode = (error as { error_code?: number | string } | undefined)?.error_code;
  switch (Number(errorCode)) {
    case 4801: // INVITE_LIMIT_EXCEEDED
      return t("workspace_settings.settings.members.modal.errors.too_many_emails", { limit: MAX_INVITES_PER_REQUEST });
    case 4802: // INVITE_ROLE_TOO_HIGH
      return t("workspace_settings.settings.members.modal.errors.role_too_high");
    case 4803: // INVITE_ALREADY_MEMBER
      return t("workspace_settings.settings.members.modal.errors.already_member");
    case 4804: // INVITE_INVALID_EMAIL
      return t("workspace_settings.settings.members.modal.errors.invalid");
    case 5900: // RATE_LIMIT_EXCEEDED
      return t("workspace_settings.settings.members.modal.errors.too_many_requests", {
        limit: MAX_INVITE_REQUESTS_PER_HOUR,
      });
    default:
      return t("something_went_wrong_please_try_again");
  }
};
