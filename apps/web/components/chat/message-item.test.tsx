/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { TChatConversation, TChatMessage } from "@plane/types";

const chat = vi.hoisted(() => ({ remove: vi.fn(() => Promise.resolve()), edit: vi.fn(), retry: vi.fn() }));
vi.mock("@/hooks/store/use-chat", () => ({ useChat: () => chat }));
vi.mock("@/hooks/store/use-workspace", () => ({ useWorkspace: () => ({ getWorkspaceBySlug: () => ({ id: "w" }) }) }));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/components/editor/lite-text", () => ({
  LiteTextEditor: ({ initialValue }: { initialValue: string }) => <div data-testid="text">{initialValue}</div>,
}));
vi.mock("./composer", () => ({ ChatComposer: () => <p>composer</p> }));
vi.mock("./avatar", () => ({ ChatAvatar: () => <i data-testid="avatar" /> }));
vi.mock("./use-chat-names", () => ({
  useChatNames: () => ({ personName: (id: string) => `name-${id}`, currentUserId: "me" }),
  formatChatClock: () => "10:00",
}));

const { ChatMessageItem } = await import("./message-item");

const group = { id: "c", can_post: true, can_moderate: false, is_direct: false } as TChatConversation;
const message = (over: Partial<TChatMessage>) =>
  ({
    id: "m1",
    client_id: "k1",
    sender_id: "sara",
    body_html: "<p>hi</p>",
    created_at: "2026-12-25T10:00:00Z",
    edited_at: null,
    is_removed: false,
    ...over,
  }) as TChatMessage;

const show = (over: Partial<TChatMessage> = {}, conversation = group, place = { isFirst: true, isLast: true }) =>
  render(
    <ChatMessageItem
      workspaceSlug="acme"
      conversation={conversation}
      message={message(over)}
      isHighlighted={false}
      {...place}
    />
  );

describe("ChatMessageItem", () => {
  beforeEach(() => vi.clearAllMocks());

  it("names the sender once per group and puts the picture at its end", () => {
    const first = show({}, group, { isFirst: true, isLast: false });
    expect(screen.getByText("name-sara")).toBeTruthy();
    expect(screen.queryByTestId("avatar")).toBeNull();
    first.unmount();

    show({}, group, { isFirst: false, isLast: true });
    expect(screen.queryByText("name-sara")).toBeNull();
    expect(screen.getByTestId("avatar")).toBeTruthy();
  });

  it("leaves names and pictures out of my own messages and of one-to-one chats", () => {
    const mine = show({ sender_id: "me" });
    expect(screen.queryByText("name-me")).toBeNull();
    expect(screen.queryByTestId("avatar")).toBeNull();
    expect(mine.container.querySelector("li")?.dataset.side).toBe("mine");
    mine.unmount();

    const theirs = show({}, { ...group, is_direct: true });
    expect(screen.queryByText("name-sara")).toBeNull();
    expect(screen.queryByTestId("avatar")).toBeNull();
    expect(theirs.container.querySelector("li")?.dataset.side).toBe("theirs");
  });

  it("draws a message of one known emoji as a sticker, and other emojis large", () => {
    const sticker = show({ body_html: "<p>🎉</p>" });
    expect(screen.getByRole("img", { name: "🎉" }).getAttribute("src")).toBe("/stickers/fluent/1f389.webp");
    expect(screen.queryByTestId("text")).toBeNull();
    sticker.unmount();

    show({ body_html: "<p>🎉🎉</p>" });
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByText("🎉🎉")).toBeTruthy();
  });

  it("shows a file sent without text as the file alone", () => {
    show({
      body_html: "<p></p>",
      attachments: [{ id: "f", name: "a.txt", size: 1, content_type: "text/plain" }],
    });
    expect(screen.queryByTestId("text")).toBeNull();
    expect(screen.getByText("a.txt")).toBeTruthy();
  });

  it("deletes my message only after a second press", () => {
    show({ sender_id: "me" });
    fireEvent.click(screen.getByRole("button", { name: "chat.delete" }));
    expect(chat.remove).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "chat.confirm_delete" }));
    expect(chat.remove).toHaveBeenCalledOnce();
  });

  it("offers no actions on someone else's message", () => {
    show();
    expect(screen.queryByRole("button")).toBeNull();
  });
});
