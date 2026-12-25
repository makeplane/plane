/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { TChatConversation } from "@plane/types";

const store = vi.hoisted(() => ({
  currentWorkspace: { name: "Acme" } as { name: string } | null,
  projects: { p1: { name: "Rocket" } } as Record<string, { name: string }>,
}));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/store/use-workspace", () => ({ useWorkspace: () => store }));
vi.mock("@/hooks/store/use-project", () => ({
  useProject: () => ({ getPartialProjectById: (id: string) => store.projects[id] }),
}));
vi.mock("@/hooks/store/use-member", () => ({
  useMember: () => ({ getUserDetails: (id: string) => ({ display_name: `name-${id}` }) }),
}));
vi.mock("@/hooks/store/user", () => ({ useUser: () => ({ data: { id: "me" } }) }));

const { useChatNames } = await import("./use-chat-names");

const nameOf = (conversation: Partial<TChatConversation>) =>
  renderHook(() => useChatNames()).result.current.conversationName({
    member_ids: [],
    ...conversation,
  } as unknown as TChatConversation);

describe("conversationName", () => {
  beforeEach(() => {
    store.currentWorkspace = { name: "Acme" };
  });

  it("has the workspace name in the workspace chat", () => {
    expect(nameOf({ kind: "workspace" })).toBe("Acme – chat.workspace_chat");
  });

  it("has the project name in a project chat", () => {
    expect(nameOf({ kind: "project", project_id: "p1" })).toBe("Rocket – chat.project_chat");
  });

  it("falls back to the plain label while the names are not loaded", () => {
    store.currentWorkspace = null;

    expect(nameOf({ kind: "workspace" })).toBe("chat.workspace_chat");
    expect(nameOf({ kind: "project", project_id: "unknown" })).toBe("chat.project_chat");
  });

  it("keeps private chats named after their people or their own name", () => {
    expect(nameOf({ kind: "private", member_ids: ["me", "sara"] })).toBe("name-sara");
    expect(nameOf({ kind: "private", name: "Lunch" })).toBe("Lunch");
  });
});
