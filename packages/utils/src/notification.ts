/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { stripAndTruncateHTML } from "./string";

export const sanitizeCommentForNotification = (mentionContent: string | undefined) =>
  mentionContent
    ? stripAndTruncateHTML(
        mentionContent.replace(/<mention-component\b[^>]*\blabel="([^"]*)"[^>]*><\/mention-component>/g, "$1")
      )
    : mentionContent;

/**
 * Whether a notification is snoozed at `nowMs`. A snooze whose time has passed no longer counts,
 * so the notification is back in the inbox, as the API lists it. In MobX views, pass
 * `now(...)` from mobx-utils so the view updates when the snooze ends.
 */
export const isNotificationSnoozed = (snoozedTill: string | null | undefined, nowMs: number = Date.now()): boolean =>
  !!snoozedTill && new Date(snoozedTill).getTime() > nowMs;
