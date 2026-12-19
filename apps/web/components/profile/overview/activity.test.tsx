/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@plane/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => `T:${key}` }),
}));
vi.mock("swr", () => ({
  default: () => ({
    data: {
      results: [
        { id: "a1", field: null, created_at: "2026-01-01T00:00:00Z", actor_detail: { id: "me", display_name: "Me" } },
      ],
    },
  }),
}));
vi.mock("../profile-user-context", () => ({ useProfileUser: () => ({ workspaceSlug: "acme", userId: "me" }) }));
vi.mock("@/hooks/store/user", () => ({
  useUser: () => ({ data: { id: "me" } }),
  useUserProfile: () => ({ calendarSystem: "gregorian" }),
}));
vi.mock("@/components/core/activity", () => ({
  ActivityMessage: () => <span>message</span>,
  IssueLink: () => <span>TEST-1</span>,
}));
vi.mock("@/services/user.service", () => ({ UserService: vi.fn() }));

import { ProfileActivity } from "./activity";

describe("ProfileActivity", () => {
  it("names the current user and the creation with translated words, not English ones", () => {
    const { container } = render(<ProfileActivity />);

    const text = container.textContent ?? "";
    expect(text).toContain("T:common.you");
    expect(text).toContain("T:profile.stats.recent_activity.created");
    // what is left once the keys are taken out is what would stay untranslated
    const untranslated = text.replace(/T:[\w.]+/g, "");
    expect(untranslated).not.toMatch(/\bYou\b/);
    expect(untranslated).not.toMatch(/\bcreated\b/);
  });
});
