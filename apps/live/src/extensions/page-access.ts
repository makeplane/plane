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
  Document,
  Extension,
  Hocuspocus,
  onChangePayload,
  onConfigurePayload,
} from "@hocuspocus/server";
import { messageYjsUpdate } from "y-protocols/sync";
import { logger } from "@plane/logger";
import { Redis } from "@/extensions/redis";
import { authorizePage, PAGE_ACCESS_DENIED } from "@/lib/auth";
import { AppError } from "@/lib/errors";
import { retrySave, saveAsEditor } from "@/lib/failed-saves";
import type { HocusPocusServerContext } from "@/types";
import { AdminCommand, CloseCode, ForceCloseReason, getForceCloseMessage } from "@/types/admin-commands";
import type { ClientForceCloseMessage, RefreshAccessCommandData } from "@/types/admin-commands";

// Django announces changes to the page itself. Membership, role, project settings and sessions change in many places
// that do not, so while a page is being edited every connection to it is checked again this long after its last check.
export const RECHECK_AFTER_MS = 30_000;

// How often edits that are refused because the page is locked may lead to a check.
export const LOCKED_RECHECK_AFTER_MS = 5_000;

/**
 * Keeps what an open connection may do in step with the page. onAuthenticate asks Django once, but a page can be
 * locked, unlocked, archived or restored, and people can lose access to it, while they have it open.
 */
export class PageAccess implements Extension {
  name = "PageAccess";
  private lastChange = 0;
  // Connections being checked now; `again` asks for one more check, so a stale answer is never the last one applied.
  private checking = new WeakMap<Connection, { again: boolean }>();
  private handingOver = new WeakSet<Document>();

  async onConfigure({ instance }: onConfigurePayload) {
    const redisExt = instance.configuration.extensions.find((ext) => ext instanceof Redis);
    // Django publishes this after it saves a change.
    redisExt?.onAdminCommand<RefreshAccessCommandData>(AdminCommand.REFRESH_ACCESS, ({ docId }) =>
      this.refreshDocument(instance, docId)
    );
  }

  /** A change that arrived while the connection was being set up did not reach it. */
  async connected({ connection, instance }: connectedPayload) {
    if (this.lastChange >= ((connection.context as HocusPocusServerContext).accessCheckedAt ?? 0)) {
      await this.refresh(instance, connection);
    }
    if (!connection.readOnly) await retrySave(connection.document);
  }

  /** An edit on a locked page may mean that it was unlocked and the message was lost. */
  async beforeHandleMessage({ connection, instance, update }: beforeHandleMessagePayload) {
    const { canEdit, accessCheckedAt = 0 } = connection.context as HocusPocusServerContext;
    if (!connection.readOnly || !canEdit || Date.now() - accessCheckedAt < LOCKED_RECHECK_AFTER_MS) return;
    const message = new IncomingMessage(update);
    message.readVarString();
    if (message.readVarUint() === MessageType.Sync && message.readVarUint() === messageYjsUpdate) {
      void this.refresh(instance, connection);
    }
  }

  /** Runs on every server that has the page open, for changes made on any of them. */
  async onChange({ document, instance }: onChangePayload) {
    const due = Date.now() - RECHECK_AFTER_MS;
    for (const connection of document.getConnections()) {
      if (((connection.context as HocusPocusServerContext).accessCheckedAt ?? 0) <= due) {
        void this.refresh(instance, connection);
      }
    }
  }

  /** Checks every open connection to the page on this server again. */
  async refreshDocument(instance: Hocuspocus, documentName: string) {
    this.lastChange = Date.now();
    const document = instance.documents.get(documentName);
    if (!document) return;
    await Promise.all(document.getConnections().map((connection) => this.refresh(instance, connection)));
    await retrySave(document);
  }

  private async refresh(instance: Hocuspocus, connection: Connection) {
    const running = this.checking.get(connection);
    if (running) {
      running.again = true;
      return;
    }
    const state = { again: true };
    this.checking.set(connection, state);
    while (state.again && connection.document.hasConnection(connection)) {
      state.again = false;
      // oxlint-disable-next-line no-await-in-loop -- one check at a time, so answers apply in order
      await this.applyAccess(instance, connection);
    }
    this.checking.delete(connection);
  }

  private async applyAccess(instance: Hocuspocus, connection: Connection) {
    const { document } = connection;
    const context = connection.context as HocusPocusServerContext;
    let access: Awaited<ReturnType<typeof authorizePage>>;
    context.accessCheckedAt = Date.now();
    try {
      access = await authorizePage(context, document.name);
    } catch (error) {
      // Already logged. Anything but a refusal keeps the current access, so an API outage never stops someone's editing.
      if (error instanceof AppError && error.code === PAGE_ACCESS_DENIED) this.close(instance, connection);
      return;
    }
    // A newer check is about to answer, so do not let anyone edit on the strength of this one.
    if (this.checking.get(connection)?.again && !access.read_only && !access.frozen) return;
    const wasReadOnly = connection.readOnly;
    const couldEdit = context.canEdit;
    context.canEdit = !access.read_only;
    connection.readOnly = access.read_only || access.frozen;
    if (couldEdit && !context.canEdit) void this.handOverSave(instance, document);
    if (wasReadOnly && !connection.readOnly) {
      // Edits sent while read-only were refused, and the client does not resend them: ask for what the server lacks.
      const syncStepOne = new OutgoingMessage(document.name).createSyncMessage().writeFirstSyncStepFor(document);
      connection.send(syncStepOne.toUint8Array());
    }
  }

  private close(instance: Hocuspocus, connection: Connection) {
    const { document } = connection;
    const reason = ForceCloseReason.ACCESS_REVOKED;
    const code = CloseCode.FORCE_CLOSE;
    const message: ClientForceCloseMessage = {
      type: "force_close",
      reason,
      code,
      message: getForceCloseMessage(reason),
    };
    // Without this message the web client takes the close for a lost connection and never leaves "reconnecting".
    connection.sendStateless(JSON.stringify(message));
    connection.close({ code, reason });

    void this.handOverSave(instance, document);
  }

  /**
   * A pending save uses the cookie of whoever edited last. That may be someone who can no longer edit, whose save Django
   * refuses, so let someone who still can save what was written.
   */
  private async handOverSave(instance: Hocuspocus, document: Document) {
    if (this.handingOver.has(document) || !instance.debouncer.isDebounced(`onStoreDocument-${document.name}`)) return;
    this.handingOver.add(document);
    try {
      await saveAsEditor(instance, document);
    } catch (error) {
      logger.error(`Handing over the save of page ${document.name} failed`, error);
    } finally {
      this.handingOver.delete(document);
    }
  }
}
