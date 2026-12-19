/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useParams: () => ({ workspaceSlug: "acme", userId: "from-route" }) }));

import { ProfileUserProvider, useProfileUser } from "./profile-user-context";

function Probe() {
  const { workspaceSlug, userId, openSection } = useProfileUser();
  return (
    <div>
      <span data-testid="slug">{workspaceSlug}</span>
      <span data-testid="user">{userId}</span>
      <button type="button" onClick={() => openSection?.("assigned")}>
        open
      </button>
    </div>
  );
}

describe("the user whose work a profile view shows", () => {
  it("is read from the route on a profile page", () => {
    render(<Probe />);

    expect(screen.getByTestId("slug").textContent).toBe("acme");
    expect(screen.getByTestId("user").textContent).toBe("from-route");
  });

  it("is given by the provider when the view sits on another page, such as the Home tab", () => {
    const openSection = vi.fn();
    render(
      <ProfileUserProvider userId="me" openSection={openSection}>
        <Probe />
      </ProfileUserProvider>
    );

    expect(screen.getByTestId("user").textContent).toBe("me");
    screen.getByText("open").click();
    expect(openSection).toHaveBeenCalledWith("assigned");
  });
});
