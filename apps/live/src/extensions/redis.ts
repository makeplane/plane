/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Redis as HocuspocusRedis } from "@hocuspocus/extension-redis";
import { Redlock } from "@sesamecare-oss/redlock";
import { OutgoingMessage } from "@hocuspocus/server";
import type { onConfigurePayload, onStoreDocumentPayload } from "@hocuspocus/server";
import { logger } from "@plane/logger";
import { AppError } from "@/lib/errors";
import { recordFailedSave } from "@/lib/failed-saves";
import { waitForRedisReady } from "@/lib/wait-for-redis";
import { redisManager } from "@/redis";
import { AdminCommand } from "@/types/admin-commands";
import type { AdminCommandData, AdminCommandHandler } from "@/types/admin-commands";

const getRedisClient = () => {
  const redisClient = redisManager.getClient();
  if (!redisClient) {
    throw new AppError("Redis client not initialized");
  }
  return redisClient;
};

export class Redis extends HocuspocusRedis {
  private adminHandlers = new Map<AdminCommand, AdminCommandHandler[]>();
  private readonly ADMIN_CHANNEL = "hocuspocus:admin";

  constructor() {
    super({ redis: getRedisClient() });
    // The base class parses every message it receives as a document message, which an admin command is not.
    const [onDocumentMessage] = this.sub.listeners("messageBuffer") as ((channel: Buffer, data: Buffer) => unknown)[];
    this.sub.off("messageBuffer", onDocumentMessage);
    this.sub.on("messageBuffer", (channel: Buffer, data: Buffer) => {
      if (channel.toString() !== this.ADMIN_CHANNEL) onDocumentMessage(channel, data);
    });
  }

  async onConfigure(payload: onConfigurePayload) {
    await super.onConfigure(payload);
    // The v3 lock library otherwise SELECTs DB 0 even on a non-zero Redis connection.
    this.redlock = new Redlock([this.pub], { ...this.redlock.settings, db: getRedisClient().options.db ?? 0 });

    // Subscribe only after ioredis has completed its initial ready check.
    await waitForRedisReady(this.sub);

    // Subscribe to admin channel
    try {
      await this.sub.subscribe(this.ADMIN_CHANNEL);
      logger.info(`[Redis] Subscribed to admin channel: ${this.ADMIN_CHANNEL}`);
    } catch (error) {
      logger.error(`[Redis] Failed to subscribe to admin channel:`, error);
      throw error;
    }

    // Listen for admin messages
    this.sub.on("message", this.handleAdminMessage);
    logger.info(`[Redis] Attached admin message listener`);
  }

  /** Skips the save while another server saves the page. That one may lack changes made here, so save again later. */
  async onStoreDocument(payload: onStoreDocumentPayload) {
    try {
      await super.onStoreDocument(payload);
    } catch (error) {
      recordFailedSave(payload);
      // Without a message, so that the page can be saved again (see storeDocument in database.ts).
      throw new Error("", { cause: error });
    }
  }

  private handleAdminMessage = async (channel: string, message: string) => {
    if (channel !== this.ADMIN_CHANNEL) return;

    try {
      const data = JSON.parse(message) as AdminCommandData;

      // Validate command
      if (!data.command || !Object.values(AdminCommand).includes(data.command as AdminCommand)) {
        logger.warn(`[Redis] Invalid admin command received: ${data.command}`);
        return;
      }

      const handlers = this.adminHandlers.get(data.command);

      if (handlers) {
        await Promise.all(handlers.map((handler) => handler(data)));
      } else {
        logger.warn(`[Redis] No handler registered for admin command: ${data.command}`);
      }
    } catch (error) {
      logger.error("[Redis] Error handling admin message:", error);
    }
  };

  /**
   * Register handler for an admin command
   */
  public onAdminCommand<T extends AdminCommandData = AdminCommandData>(
    command: AdminCommand,
    handler: AdminCommandHandler<T>
  ) {
    // More than one extension may act on a command
    this.adminHandlers.set(command, [...(this.adminHandlers.get(command) ?? []), handler as AdminCommandHandler]);
    logger.info(`[Redis] Registered admin command: ${command}`);
  }

  /**
   * Publish admin command to global channel
   */
  public async publishAdminCommand<T extends AdminCommandData>(data: T): Promise<number> {
    // Validate command data
    if (!data.command || !Object.values(AdminCommand).includes(data.command)) {
      throw new AppError(`Invalid admin command: ${data.command}`);
    }

    const message = JSON.stringify(data);
    const receivers = await this.pub.publish(this.ADMIN_CHANNEL, message);

    logger.info(`[Redis] Published "${data.command}" command, received by ${receivers} server(s)`);
    return receivers;
  }

  async onDestroy() {
    // Unsubscribe from admin channel
    try {
      await this.sub.unsubscribe(this.ADMIN_CHANNEL);
    } catch (error) {
      logger.error(`[Redis] Error unsubscribing from admin channel:`, error);
    }

    // Remove the message listener to prevent memory leaks
    this.sub.removeListener("message", this.handleAdminMessage);
    logger.info(`[Redis] Removed admin message listener`);

    await super.onDestroy();
  }

  /**
   * Broadcast a message to a document across all servers via Redis.
   * Uses empty identifier so ALL servers process the message.
   */
  public async broadcastToDocument(documentName: string, payload: unknown): Promise<number> {
    const stringPayload = typeof payload === "string" ? payload : JSON.stringify(payload);

    const message = new OutgoingMessage(documentName).writeBroadcastStateless(stringPayload);

    const emptyPrefix = Buffer.from([0]);
    const channel = `${this.configuration.prefix}:${documentName}`;
    const encodedMessage = Buffer.concat([emptyPrefix, Buffer.from(message.toUint8Array())]);

    const result = await this.pub.publish(channel, encodedMessage);

    logger.info(`REDIS_EXTENSION: Published to ${documentName}, ${result} subscribers`);

    return result;
  }
}
