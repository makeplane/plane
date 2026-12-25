/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams() }));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/store/use-chat", () => ({
  useChat: () => ({ getConversation: () => undefined, unreadNotifications: 0, isLoaded: true }),
}));
vi.mock("@/components/workspace/sidebar/quick-actions", () => ({
  SidebarQuickActions: () => <button type="button">new work item</button>,
}));
vi.mock("./conversation-list", () => ({ ChatConversationList: () => null }));
vi.mock("./conversation-view", () => ({ ChatConversationView: () => null }));
vi.mock("./new-chat-modal", () => ({ NewChatModal: () => null }));
vi.mock("./notification-list", () => ({ ChatNotificationList: () => null }));

const { ChatRoot } = await import("./root");

describe("the chat list column", () => {
  it("starts with New work item, then New chat outlined in the accent colour, then the tabs", () => {
    const view = render(<ChatRoot workspaceSlug="acme" />);

    const names = view.getAllByRole("button").map((button) => button.textContent);
    expect(names).toEqual(["new work item", "chat.new_chat", "chat.conversations", "chat.notifications"]);
    expect(view.getByRole("button", { name: "chat.new_chat" }).classList).toContain("border-accent-strong");
  });
});
