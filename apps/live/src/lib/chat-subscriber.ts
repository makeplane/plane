/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type Redis from "ioredis";
import { logger } from "@plane/logger";
import { chatHub } from "@/lib/chat-hub";
import { redisManager } from "@/redis";

const CHANNEL = "chat:events";
let subscriber: Redis | null = null;

/** A subscribed connection can do nothing else, so chat takes its own. */
export async function startChatSubscriber(): Promise<void> {
  const client = redisManager.getClient();
  if (!client) {
    logger.warn("CHAT: no Redis, so messages will not arrive live");
    return;
  }
  subscriber = client.duplicate();
  subscriber.on("message", (_channel: string, payload: string) => chatHub.dispatch(payload));
  await subscriber.subscribe(CHANNEL);
}

export async function stopChatSubscriber(): Promise<void> {
  chatHub.closeAll();
  const current = subscriber;
  subscriber = null;
  if (!current) return;
  try {
    await current.quit();
  } catch (error) {
    logger.error("CHAT: failed to close the subscriber", error);
    current.disconnect();
  }
}
