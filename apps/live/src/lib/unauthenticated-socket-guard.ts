/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { RawData, WebSocket } from "ws";

// Hocuspocus queues every message of a socket that has not authenticated yet, so bound what such a socket may send.
export const UNAUTHENTICATED_MAX_BYTES = 1024 * 1024;
export const UNAUTHENTICATED_TIMEOUT_MS = 10_000;
// Largest frame any socket may send (ws defaults to 100 MiB).
export const WS_MAX_PAYLOAD_BYTES = 10 * 1024 * 1024;

const POLICY_VIOLATION = 1008;

// ws 7 delivers text frames as strings, which have no byteLength.
const byteLength = (data: RawData | string): number => {
  if (typeof data === "string") return Buffer.byteLength(data);
  if (Array.isArray(data)) return data.reduce((total, chunk) => total + chunk.length, 0);
  return data.byteLength;
};

/**
 * Closes the socket if it stays unauthenticated for too long or sends too much meanwhile.
 * @returns a function to call once the socket has authenticated
 */
export const guardUnauthenticatedSocket = (
  ws: WebSocket,
  { maxBytes = UNAUTHENTICATED_MAX_BYTES, timeoutMs = UNAUTHENTICATED_TIMEOUT_MS } = {}
): (() => void) => {
  let received = 0;
  const reject = () => {
    // close() alone leaves the socket readable until the peer answers (up to 30 s), so stop listening and drop it.
    ws.off("message", onMessage);
    ws.close(POLICY_VIOLATION, "Authentication required");
    ws.terminate();
  };
  const timer = setTimeout(reject, timeoutMs);
  const onMessage = (data: RawData | string) => {
    received += byteLength(data);
    if (received > maxBytes) reject();
  };
  const markAuthenticated = () => {
    clearTimeout(timer);
    ws.off("message", onMessage);
  };
  ws.on("message", onMessage);
  ws.once("close", markAuthenticated);
  return markAuthenticated;
};
