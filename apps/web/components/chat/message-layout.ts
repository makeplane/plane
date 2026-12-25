/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TChatMessage } from "@plane/types";

/** A pause after which the same person starts a new group. */
const GROUP_PAUSE_MS = 10 * 60 * 1000;

export type TArrangedMessage = {
  message: TChatMessage;
  /** opens a day, so its date is written above it */
  startsDay: boolean;
  /** first and last of what one person wrote in a row */
  isFirst: boolean;
  isLast: boolean;
};

const dayOf = (message: TChatMessage) => new Date(message.created_at).toDateString();

const isJoined = (above: TChatMessage | undefined, below: TChatMessage | undefined) =>
  !!above &&
  !!below &&
  above.sender_id === below.sender_id &&
  dayOf(above) === dayOf(below) &&
  new Date(below.created_at).getTime() - new Date(above.created_at).getTime() < GROUP_PAUSE_MS;

export function arrangeMessages(messages: TChatMessage[]): TArrangedMessage[] {
  return messages.map((message, index) => {
    const above = messages[index - 1];
    return {
      message,
      startsDay: !above || dayOf(above) !== dayOf(message),
      isFirst: !isJoined(above, message),
      isLast: !isJoined(message, messages[index + 1]),
    };
  });
}
