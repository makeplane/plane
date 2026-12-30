/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { IncomingMessage, MessageType } from "@hocuspocus/server";
import type { beforeHandleMessagePayload, onStatelessPayload } from "@hocuspocus/server";
import { DocumentCollaborativeEvents } from "@plane/editor/lib";
import type { TDocumentEventsServer } from "@plane/editor/lib";
import type { HocusPocusServerContext } from "@/types";

/**
 * Broadcast the client event to all the clients so that they can update their state
 * @param param0
 */
export const onStateless = async ({ payload, document, connection }: onStatelessPayload) => {
  const response = DocumentCollaborativeEvents[payload as TDocumentEventsServer]?.client;
  // Only someone who may edit may announce page events to the other clients. A locked page makes every connection
  // read-only, but the person who locked or unlocked it still has to announce that.
  if (response && (connection.context as HocusPocusServerContext).canEdit) {
    document.broadcastStateless(response);
  }
};

/**
 * Hocuspocus relays a client-sent BroadcastStateless message to every connection of the document without calling
 * onStateless or checking readOnly. Clients only ever send Stateless (handled above), so close any that send it.
 */
export const beforeHandleMessage = async ({ update }: beforeHandleMessagePayload) => {
  const message = new IncomingMessage(update);
  message.readVarString();
  if (message.readVarUint() === MessageType.BroadcastStateless) {
    throw new Error("Clients may not broadcast stateless messages");
  }
};
