/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import type { TChatEvent, TChatMessage } from "@plane/types";

const service = vi.hoisted(() => ({ conversations: vi.fn(), notifications: vi.fn(), messages: vi.fn() }));
vi.mock("@/services/chat.service", () => ({
  ChatService: class {
    conversations = service.conversations;
    notifications = service.notifications;
    messages = service.messages;
  },
}));

const { ChatStore } = await import("./chat.store");

const message = (minute: number, body = `m${minute}`): TChatMessage => ({
  id: `id${minute}`,
  client_id: `client${minute}`,
  conversation_id: "c1",
  sender_id: "u2",
  body_html: body,
  attachments: [],
  created_at: `2026-12-24T10:${String(minute).padStart(2, "0")}:00Z`,
  edited_at: null,
  is_removed: false,
});
const page = (rows: TChatMessage[], hasMoreBefore = true) => ({
  results: rows,
  has_more_before: hasMoreBefore,
  has_more_after: false,
});

async function openChat(rows: TChatMessage[]) {
  const store = new ChatStore({ user: { data: { id: "u1" } } } as never);
  service.conversations.mockResolvedValue([{ id: "c1", unread_count: 0 }]);
  service.notifications.mockResolvedValue([]);
  await store.fetchConversations("acme");
  service.messages.mockResolvedValueOnce(page(rows));
  await store.fetchMessages("acme", "c1");
  store.setActive("c1");
  return store;
}
const bodies = (store: InstanceType<typeof ChatStore>) => store.messages.c1.map((row) => row.body_html);

describe("ChatStore", () => {
  beforeEach(() => vi.clearAllMocks());

  it.each(["message.updated", "message.removed"] as const)(
    "does not add a message that is not on screen for %s",
    async (type) => {
      const store = await openChat([message(30), message(31)]);

      store.applyEvent("acme", { type, workspace_slug: "acme", conversation_id: "c1", data: message(1) } as TChatEvent);

      expect(bodies(store)).toEqual(["m30", "m31"]);
    }
  );

  it("applies an edit to a message on screen", async () => {
    const store = await openChat([message(30)]);

    store.applyEvent("acme", {
      type: "message.updated",
      workspace_slug: "acme",
      conversation_id: "c1",
      data: message(30, "edited"),
    });

    expect(bodies(store)).toEqual(["edited"]);
  });

  it("keeps the older messages already read when it catches up", async () => {
    const store = await openChat([message(10), message(30)]);
    service.messages.mockResolvedValueOnce(page([message(30, "edited"), message(40)]));

    await store.catchUp("acme");

    expect(bodies(store)).toEqual(["m10", "edited", "m40"]);
  });

  it("starts again from the latest page when too much was missed", async () => {
    const store = await openChat([message(10)]);
    service.messages.mockResolvedValueOnce(page([message(40), message(41)]));

    await store.catchUp("acme");

    expect(bodies(store)).toEqual(["m40", "m41"]);
    expect(store.pages.c1.hasMoreBefore).toBe(true);
  });
});
