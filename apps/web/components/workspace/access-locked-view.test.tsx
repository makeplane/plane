/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@plane/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key, i18n: { language: "en" } }),
}));
vi.mock("@/hooks/use-app-router", () => ({ useAppRouter: () => ({ push: vi.fn() }) }));

import { AccessLockedView } from "./access-locked-view";

describe("AccessLockedView", () => {
  it("shows the billing button to an admin", () => {
    render(<AccessLockedView workspaceSlug="acme" isAdmin trialEndsAt="2026-01-05T00:00:00Z" />);

    expect(screen.getByText("workspace_access.locked.go_to_billing")).toBeTruthy();
    expect(screen.queryByText("workspace_access.locked.member_message")).toBeNull();
  });

  it("shows only the message to a member, with no billing button", () => {
    render(<AccessLockedView workspaceSlug="acme" isAdmin={false} trialEndsAt={null} />);

    expect(screen.getByText("workspace_access.locked.member_message")).toBeTruthy();
    expect(screen.queryByText("workspace_access.locked.go_to_billing")).toBeNull();
  });
});
