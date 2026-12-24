/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { logger } from "@plane/logger";

export type TChatSocket = {
  readyState: number;
  send: (data: string) => void;
  close: (code?: number, reason?: string) => void;
};

const OPEN = 1;
const GOING_AWAY = 1001;

/** The chat sockets of this instance, by user. Who may hear an event is decided by the API. */
export class ChatHub {
  private sockets = new Map<string, Set<TChatSocket>>();

  add(userId: string, socket: TChatSocket): () => void {
    const own = this.sockets.get(userId) ?? new Set<TChatSocket>();
    own.add(socket);
    this.sockets.set(userId, own);
    return () => {
      own.delete(socket);
      if (own.size === 0) this.sockets.delete(userId);
    };
  }

  dispatch(raw: string): void {
    let recipients: unknown;
    let event: Record<string, unknown>;
    try {
      ({ recipients, ...event } = JSON.parse(raw));
    } catch (error) {
      logger.warn("CHAT_HUB: ignored a malformed event", error);
      return;
    }
    if (!Array.isArray(recipients)) return;

    const message = JSON.stringify(event);
    for (const userId of recipients) {
      for (const socket of this.sockets.get(String(userId)) ?? []) {
        if (socket.readyState === OPEN) socket.send(message);
      }
    }
  }

  closeAll(): void {
    for (const own of this.sockets.values()) {
      for (const socket of own) socket.close(GOING_AWAY, "Server is shutting down");
    }
    this.sockets.clear();
  }
}

export const chatHub = new ChatHub();
