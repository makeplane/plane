/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it, vi } from "vitest";

import { ChatHub } from "@/lib/chat-hub";
import { isAllowedChatOrigin } from "@/lib/chat-origin";

const socket = () => ({ readyState: 1, send: vi.fn(), close: vi.fn() });
const event = (recipients: string[]) =>
  JSON.stringify({ type: "message.created", recipients, conversation_id: "c1", data: { body_html: "<p>hi</p>" } });

describe("ChatHub", () => {
  it("sends an event only to the recipients' sockets, without the recipient list", () => {
    const hub = new ChatHub();
    const mine = socket();
    const theirs = socket();
    hub.add("a", mine);
    hub.add("b", theirs);

    hub.dispatch(event(["a"]));

    expect(JSON.parse(mine.send.mock.calls[0][0])).toEqual({
      type: "message.created",
      conversation_id: "c1",
      data: { body_html: "<p>hi</p>" },
    });
    expect(theirs.send).not.toHaveBeenCalled();
  });

  it("reaches every tab of a user", () => {
    const hub = new ChatHub();
    const tabs = [socket(), socket()];
    tabs.forEach((tab) => hub.add("a", tab));

    hub.dispatch(event(["a"]));

    tabs.forEach((tab) => expect(tab.send).toHaveBeenCalledOnce());
  });

  it("stops sending after the socket is removed", () => {
    const hub = new ChatHub();
    const mine = socket();
    const remove = hub.add("a", mine);

    remove();
    hub.dispatch(event(["a"]));

    expect(mine.send).not.toHaveBeenCalled();
  });

  it("ignores malformed payloads", () => {
    const hub = new ChatHub();
    hub.add("a", socket());

    expect(() => ["nonsense", "{}", "null"].forEach((raw) => hub.dispatch(raw))).not.toThrow();
  });
});

describe("isAllowedChatOrigin", () => {
  it("allows the same host or a listed origin and rejects others", () => {
    const listed = ["http://localhost:3000"];

    expect(isAllowedChatOrigin("https://app.example.com", "app.example.com", [])).toBe(true);
    expect(isAllowedChatOrigin("http://localhost:3000", "localhost:3100", listed)).toBe(true);
    expect(isAllowedChatOrigin("https://evil.example", "app.example.com", listed)).toBe(false);
    expect(isAllowedChatOrigin(undefined, "app.example.com", listed)).toBe(false);
    expect(isAllowedChatOrigin("null", "app.example.com", [""])).toBe(false);
  });
});
