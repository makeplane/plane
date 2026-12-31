/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { IncomingMessage } from "@hocuspocus/server";
import type { RawData, WebSocket } from "ws";

// Largest frame any socket may send (ws defaults to 100 MiB).
export const WS_MAX_PAYLOAD_BYTES = 10 * 1024 * 1024;
// Hocuspocus queues every message for a document that has no connection on the socket, so bound what those may add up to.
export const UNAUTHENTICATED_MAX_BYTES = 1024 * 1024;
export const UNAUTHENTICATED_TIMEOUT_MS = 10_000;
// A client may send its whole cached copy of a page, up to one full frame, and more edits while the page still loads.
export const AUTHENTICATED_MAX_BYTES = 2 * WS_MAX_PAYLOAD_BYTES;
// What a queued message costs in memory besides its own bytes, measured at about 1 KB when it names a new document.
export const MESSAGE_OVERHEAD_BYTES = 1024;

const POLICY_VIOLATION = 1008;

// ws 7 delivers text frames as strings, which have no byteLength.
const byteLength = (data: RawData | string): number => {
  if (typeof data === "string") return Buffer.byteLength(data);
  if (Array.isArray(data)) return data.reduce((total, chunk) => total + chunk.length, 0);
  return data.byteLength;
};

/**
 * Closes the socket if it stays unauthenticated for too long, or if it sends too much, before or after it
 * authenticates, for documents it has no connection to.
 * @param isConnected - whether the socket has a connection to the document now
 * @returns a function to call once the socket has authenticated
 */
export const guardUnauthenticatedSocket = (
  ws: WebSocket,
  isConnected: (documentName: string) => boolean,
  {
    maxBytes = UNAUTHENTICATED_MAX_BYTES,
    authenticatedMaxBytes = AUTHENTICATED_MAX_BYTES,
    messageOverhead = MESSAGE_OVERHEAD_BYTES,
    timeoutMs = UNAUTHENTICATED_TIMEOUT_MS,
  } = {}
): (() => void) => {
  let queued = 0;
  let limit = maxBytes;
  const reject = () => {
    // close() alone leaves the socket readable until the peer answers (up to 30 s), so stop listening and drop it.
    ws.off("message", onMessage);
    ws.close(POLICY_VIOLATION, "Authentication required");
    ws.terminate();
  };
  const timer = setTimeout(reject, timeoutMs);
  const isQueued = (data: RawData | string) => {
    try {
      return !isConnected(new IncomingMessage(data).readVarString());
    } catch {
      // Hocuspocus closes a socket that sends a message it cannot read; until then the message counts.
      return true;
    }
  };
  const onMessage = (data: RawData | string) => {
    if (!isQueued(data)) return;
    queued += byteLength(data) + messageOverhead;
    if (queued > limit) reject();
  };
  ws.on("message", onMessage);
  ws.once("close", () => clearTimeout(timer));
  return () => {
    clearTimeout(timer);
    limit = authenticatedMaxBytes;
  };
};
