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

const byteLength = (data: RawData) =>
  Array.isArray(data) ? data.reduce((total, chunk) => total + chunk.length, 0) : data.byteLength;

/**
 * Closes the socket if it stays unauthenticated for too long or sends too much meanwhile.
 * @returns a function to call once the socket has authenticated
 */
export const guardUnauthenticatedSocket = (
  ws: WebSocket,
  { maxBytes = UNAUTHENTICATED_MAX_BYTES, timeoutMs = UNAUTHENTICATED_TIMEOUT_MS } = {}
): (() => void) => {
  let received = 0;
  const reject = () => ws.close(POLICY_VIOLATION, "Authentication required");
  const timer = setTimeout(reject, timeoutMs);
  const onMessage = (data: RawData) => {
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
