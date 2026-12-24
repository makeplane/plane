/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { TChatMessage } from "@plane/types";
import { formatFileSize, chatSocketUrl, mergeMessages } from "./chat.helpers";

const message = (id: string, overrides: Partial<TChatMessage> = {}): TChatMessage => ({
  id,
  conversation_id: "c",
  sender_id: "me",
  body_html: "<p>hi</p>",
  client_id: `client-${id}`,
  created_at: "2026-01-01T10:00:00+00:00",
  edited_at: null,
  is_removed: false,
  ...overrides,
});

describe("mergeMessages", () => {
  it("shows my message once when the socket echo arrives before the response", () => {
    const sending = message("client-1", { client_id: "client-1", status: "sending" });
    const saved = message("s1", { client_id: "client-1" });

    const rows = mergeMessages(mergeMessages([sending], [saved]), [saved]);

    expect(rows).toEqual([saved]);
  });

  it("keeps created_at then id order", () => {
    const late = message("a", { created_at: "2026-01-01T11:00:00+00:00" });
    const rows = mergeMessages([late], [message("c"), message("b")]);

    expect(rows.map((row) => row.id)).toEqual(["b", "c", "a"]);
  });

  it("replaces a message on edit and on removal", () => {
    const edited = message("a", { body_html: "<p>new</p>", edited_at: "2026-01-01T10:05:00+00:00" });
    const removed = message("a", { body_html: "", is_removed: true });

    expect(mergeMessages([message("a")], [edited])).toEqual([edited]);
    expect(mergeMessages([edited], [removed])).toEqual([removed]);
  });

  it("does not merge two people who used the same client id", () => {
    const rows = mergeMessages(
      [message("a", { client_id: "x" })],
      [message("b", { client_id: "x", sender_id: "you" })]
    );

    expect(rows).toHaveLength(2);
  });
});

describe("chatSocketUrl", () => {
  it("builds a wss url from an https base and falls back to the page origin", () => {
    expect(chatSocketUrl("https://live.example.com", "/live", "http://page")).toBe("wss://live.example.com/live/chat/");
    expect(chatSocketUrl("", "/live", "http://localhost:3000")).toBe("ws://localhost:3000/live/chat/");
    expect(chatSocketUrl("  ", "", "https://app.example.com")).toBe("wss://app.example.com/chat/");
  });
});

describe("formatFileSize", () => {
  it("names the size in the largest unit that keeps it readable", () => {
    expect(formatFileSize(900)).toBe("900 B");
    expect(formatFileSize(2048)).toBe("2 KB");
    expect(formatFileSize(1572864)).toBe("1.5 MB");
  });
});
