/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

// every key comes back as "T:<key>", so an English word on the page is a string that does not translate
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => `T:${key}` }) }));
vi.mock("swr", () => ({
  default: () => ({
    data: [{ id: "r1", title: "Reviewer", description: "Maintains the pages" }],
    error: undefined,
    isLoading: false,
    mutate: vi.fn(),
  }),
}));
vi.mock("@/hooks/store/user", () => ({ useUserPermissions: () => ({ allowPermissions: () => true }) }));
vi.mock("@/services/team.service", () => ({ teamService: {} }));
vi.mock("@plane/blocks/toast", () => ({ setToast: vi.fn() }));

import { TeamRolesRoot } from "./roles-root";

const ENGLISH_WORDS = [
  "New role",
  "Role title",
  "What this role does",
  "Add role",
  "Loading roles",
  "No roles yet",
  "Cancel",
  "Save",
  "Edit",
  "Delete",
];

describe("TeamRolesRoot in another language", () => {
  it("takes every word of the page from the translation, not from English", () => {
    const { container } = render(<TeamRolesRoot workspaceSlug="acme" />);

    const text = container.textContent ?? "";
    const placeholders = [...container.querySelectorAll("[placeholder]")].map((el) => el.getAttribute("placeholder"));
    const visible = `${text} ${placeholders.join(" ")}`;
    for (const word of ENGLISH_WORDS) {
      expect(visible).not.toContain(word);
    }
    expect(text).toContain("T:team_hub.new_role");
    expect(text).toContain("T:team_hub.edit");
    expect(placeholders).toContain("T:team_hub.role_title");
  });
});
