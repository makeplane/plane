/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const chat = vi.hoisted(() => ({ catchUp: vi.fn(() => Promise.resolve()), applyEvent: vi.fn() }));
vi.mock("@/hooks/store/use-chat", () => ({ useChat: () => chat }));
vi.mock("@/hooks/use-workspace-feature-flag", () => ({ useWorkspaceFeatureFlag: () => () => true }));

const { useChatSocket } = await import("./use-chat-socket");

class FakeSocket extends EventTarget {
  static last: FakeSocket;
  constructor() {
    super();
    FakeSocket.last = this;
  }
  close() {}
  receive(data: object) {
    this.dispatchEvent(new MessageEvent("message", { data: JSON.stringify(data) }));
  }
}

describe("useChatSocket", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal("WebSocket", FakeSocket);
  });

  it("catches up once the server says it is listening, not on open", () => {
    renderHook(() => useChatSocket("acme"));
    chat.catchUp.mockClear();

    FakeSocket.last.dispatchEvent(new Event("open"));
    expect(chat.catchUp).not.toHaveBeenCalled();

    FakeSocket.last.receive({ type: "ready" });
    expect(chat.catchUp).toHaveBeenCalledTimes(1);
    expect(chat.applyEvent).not.toHaveBeenCalled();
  });

  it("waits longer each time the server refuses it", () => {
    vi.useFakeTimers();
    renderHook(() => useChatSocket("acme"));
    const refuse = () => {
      const socket = FakeSocket.last;
      socket.dispatchEvent(new Event("open"));
      socket.dispatchEvent(new Event("close"));
      return socket;
    };

    const first = refuse();
    vi.advanceTimersByTime(1000);
    expect(FakeSocket.last).not.toBe(first);
    const second = refuse();
    vi.advanceTimersByTime(1000);
    expect(FakeSocket.last).toBe(second);
    vi.advanceTimersByTime(1000);
    expect(FakeSocket.last).not.toBe(second);
    vi.useRealTimers();
  });
});
