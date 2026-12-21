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
import type { HocusPocusServerContext } from "@/types";
import { AdminCommand } from "@/types/admin-commands";
import type { RefreshAccessCommandData } from "@/types/admin-commands";

/**
 * Keeps what an open connection may do in step with the page. onAuthenticate asks Django once, but a page can be
 * locked, unlocked, archived or restored while people have it open.
 */
export class PageAccess implements Extension {
  name = "PageAccess";
  private lastChange = 0;
  // Connections being checked now; `again` asks for one more check, so a stale answer is never the last one applied.
  private checking = new WeakMap<Connection, { again: boolean }>();

  async onConfigure({ instance }: onConfigurePayload) {
    const redisExt = instance.configuration.extensions.find((ext) => ext instanceof Redis);
    // Django publishes this after it saves a change.
    redisExt?.onAdminCommand<RefreshAccessCommandData>(AdminCommand.REFRESH_ACCESS, ({ docId }) =>
      this.refreshDocument(instance, docId)
    );
  }

  /** A change that arrived while the connection was being set up did not reach it. */
  async connected({ connection }: connectedPayload) {
    if (this.lastChange >= ((connection.context as HocusPocusServerContext).accessCheckedAt ?? 0))
      await this.refresh(connection);
  }

  /** An edit on a locked page may mean that it was unlocked and the message was lost, so check without waiting. */
  async beforeHandleMessage({ connection, update }: beforeHandleMessagePayload) {
    if (!connection.readOnly || !(connection.context as HocusPocusServerContext).canEdit) return;
    const message = new IncomingMessage(update);
    message.readVarString();
    if (message.readVarUint() === MessageType.Sync && message.readVarUint() === messageYjsUpdate) {
      void this.refresh(connection);
    }
  }

  /** Checks every open connection to the page on this server again. */
  async refreshDocument(instance: Hocuspocus, documentName: string) {
    this.lastChange = Date.now();
    const connections = instance.documents.get(documentName)?.getConnections() ?? [];
    await Promise.all(connections.map((connection) => this.refresh(connection)));
  }

  private async refresh(connection: Connection) {
    const running = this.checking.get(connection);
    if (running) {
      running.again = true;
      return;
    }
    const state = { again: true };
    this.checking.set(connection, state);
    while (state.again) {
      state.again = false;
      // oxlint-disable-next-line no-await-in-loop -- one check at a time, so answers apply in order
      await this.applyAccess(connection);
    }
    this.checking.delete(connection);
  }

  private async applyAccess(connection: Connection) {
    const { document } = connection;
    const context = connection.context as HocusPocusServerContext;
    let access: Awaited<ReturnType<typeof authorizePage>>;
    try {
      access = await authorizePage(context, document.name);
    } catch {
      // Already logged. Keep the current access, so an API outage never stops someone from editing.
      return;
    }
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
