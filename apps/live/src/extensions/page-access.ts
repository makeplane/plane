/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { IncomingMessage, MessageType, OutgoingMessage } from "@hocuspocus/server";
import type {
  beforeHandleMessagePayload,
  connectedPayload,
  Connection,
  Extension,
  Hocuspocus,
  onConfigurePayload,
} from "@hocuspocus/server";
import { messageYjsUpdate } from "y-protocols/sync";
import { Redis } from "@/extensions/redis";
import { authorizePage } from "@/lib/auth";
import { retrySave } from "@/lib/failed-saves";
import type { HocusPocusServerContext } from "@/types";
import { AdminCommand } from "@/types/admin-commands";
import type { RefreshAccessCommandData } from "@/types/admin-commands";

// How often edits that are refused because the page is locked may lead to a check.
export const LOCKED_RECHECK_AFTER_MS = 5_000;

/**
 * Keeps what an open connection may do in step with the page. onAuthenticate asks Django once, but a page can be
 * locked, unlocked, archived or restored while people have it open.
 */
export class PageAccess implements Extension {
  name = "PageAccess";
  private lastChange = 0;
  // Connections being checked now; `again` asks for one more check, so a stale answer is never the last one applied.
  private checking = new WeakMap<Connection, { again: boolean; done: Promise<void> }>();
  // Checks that a connection's messages wait for: those of an announced change, so that no edit slips in before them.
  private awaited = new WeakMap<Connection, Promise<void>>();

  async onConfigure({ instance }: onConfigurePayload) {
    const redisExt = instance.configuration.extensions.find((ext) => ext instanceof Redis);
    // Django publishes this after it saves a change.
    redisExt?.onAdminCommand<RefreshAccessCommandData>(AdminCommand.REFRESH_ACCESS, ({ docId }) =>
      this.refreshDocument(instance, docId)
    );
  }

  async connected({ connection }: connectedPayload) {
    await this.catchUp(connection);
    if (!connection.readOnly) await retrySave(connection.document);
  }

  /** An edit on a locked page may mean that it was unlocked and the message was lost. */
  async beforeHandleMessage({ connection, update }: beforeHandleMessagePayload) {
    await this.catchUp(connection);
    const { canEdit, accessCheckedAt = 0 } = connection.context as HocusPocusServerContext;
    if (!connection.readOnly || !canEdit || Date.now() - accessCheckedAt < LOCKED_RECHECK_AFTER_MS) return;
    const message = new IncomingMessage(update);
    message.readVarString();
    if (message.readVarUint() === MessageType.Sync && message.readVarUint() === messageYjsUpdate) {
      void this.refresh(connection);
    }
  }

  /** Checks every open connection to the page on this server again. */
  async refreshDocument(instance: Hocuspocus, documentName: string) {
    this.lastChange = Date.now();
    const document = instance.documents.get(documentName);
    if (!document) return;
    await Promise.all(document.getConnections().map((connection) => this.refreshFirst(connection)));
    await retrySave(document);
  }

  /** Resolves when the announced changes so far apply. One that arrived during setup did not reach the connection. */
  private catchUp(connection: Connection) {
    const { accessCheckedAt = 0 } = connection.context as HocusPocusServerContext;
    if (!this.awaited.has(connection)) {
      if (this.lastChange >= accessCheckedAt) return this.refreshFirst(connection);
      this.awaited.set(connection, Promise.resolve());
    }
    return this.awaited.get(connection);
  }

  private refreshFirst(connection: Connection) {
    const check = this.refresh(connection);
    this.awaited.set(connection, check);
    return check;
  }

  private refresh(connection: Connection): Promise<void> {
    const running = this.checking.get(connection);
    if (running) {
      running.again = true;
      return running.done;
    }
    const state = { again: true, done: Promise.resolve() };
    this.checking.set(connection, state);
    const check = async () => {
      while (state.again) {
        state.again = false;
        // oxlint-disable-next-line no-await-in-loop -- one check at a time, so answers apply in order
        await this.applyAccess(connection);
      }
      this.checking.delete(connection);
    };
    state.done = check();
    return state.done;
  }

  private async applyAccess(connection: Connection) {
    const { document } = connection;
    const context = connection.context as HocusPocusServerContext;
    let access: Awaited<ReturnType<typeof authorizePage>>;
    context.accessCheckedAt = Date.now();
    try {
      access = await authorizePage(context, document.name);
    } catch {
      // Already logged. Keep the current access, so an API outage never stops someone from editing.
      return;
    }
    // A newer check is about to answer, so do not let anyone edit on the strength of this one.
    if (this.checking.get(connection)?.again && !access.read_only && !access.frozen) return;
    const wasReadOnly = connection.readOnly;
    context.canEdit = !access.read_only;
    connection.readOnly = access.read_only || access.frozen;
    if (wasReadOnly && !connection.readOnly) {
      // Edits sent while read-only were refused, and the client does not resend them: ask for what the server lacks.
      const syncStepOne = new OutgoingMessage(document.name).createSyncMessage().writeFirstSyncStepFor(document);
      connection.send(syncStepOne.toUint8Array());
    }
  }
}
