/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const chat = vi.hoisted(() => ({
  isLoaded: true,
  projectConversation: vi.fn(),
  fetchConversations: vi.fn(() => Promise.resolve()),
}));
vi.mock("@/hooks/store/use-chat", () => ({ useChat: () => chat }));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("./conversation-view", () => ({ ChatConversationView: () => <p>the chat</p> }));

const { ProjectChat } = await import("./project-chat");

describe("ProjectChat", () => {
  beforeEach(() => vi.clearAllMocks());

  it("asks for the chat of a project that is not in the list yet", () => {
    const view = render(<ProjectChat workspaceSlug="acme" projectId="p-new" />);

    expect(chat.fetchConversations).toHaveBeenCalledWith("acme");
    expect(view.getByText("chat.loading")).toBeTruthy();
  });

  it("shows the chat it has without asking again", () => {
    chat.projectConversation.mockReturnValue({ id: "c1" });

    const view = render(<ProjectChat workspaceSlug="acme" projectId="p1" />);

    expect(view.getByText("the chat")).toBeTruthy();
    expect(chat.fetchConversations).not.toHaveBeenCalled();
  });
});
