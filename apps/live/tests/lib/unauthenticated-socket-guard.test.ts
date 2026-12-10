/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { EventEmitter } from "node:events";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { guardUnauthenticatedSocket } from "@/lib/unauthenticated-socket-guard";

const socket = () => Object.assign(new EventEmitter(), { close: vi.fn() });
const guard = (ws: ReturnType<typeof socket>) =>
  guardUnauthenticatedSocket(ws as never, { maxBytes: 100, timeoutMs: 1000 });

describe("guardUnauthenticatedSocket", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("closes a socket that sends more than the budget before authenticating", () => {
    const ws = socket();
    guard(ws);
    ws.emit("message", Buffer.alloc(60));
    expect(ws.close).not.toHaveBeenCalled();
    ws.emit("message", Buffer.alloc(60));
    expect(ws.close).toHaveBeenCalledOnce();
  });

  it("closes a socket that never authenticates", () => {
    const ws = socket();
    guard(ws);
    vi.advanceTimersByTime(1001);
    expect(ws.close).toHaveBeenCalledOnce();
  });

  it("leaves an authenticated socket alone", () => {
    const ws = socket();
    guard(ws)();
    ws.emit("message", Buffer.alloc(1000));
    vi.advanceTimersByTime(5000);
    expect(ws.close).not.toHaveBeenCalled();
  });
});
