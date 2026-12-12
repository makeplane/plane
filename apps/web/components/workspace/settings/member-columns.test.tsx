/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EUserPermissions } from "@plane/constants";

const state = vi.hoisted(() => ({ isAdmin: false }));

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode; className?: string }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));
vi.mock("@/hooks/store/use-member", () => ({
  useMember: () => ({ workspace: { updateMember: vi.fn() } }),
}));
vi.mock("@/hooks/store/user", () => ({
  useUser: () => ({ data: { id: "someone-else" } }),
  useUserPermissions: () => ({
    allowPermissions: () => state.isAdmin,
  }),
}));

import type { RowData } from "./member-columns";
import { AccountTypeColumn, NameColumn } from "./member-columns";

const row = (overrides: Partial<RowData> = {}): RowData =>
  ({
    member: {
      id: "m1",
      first_name: "mo",
      last_name: "kh",
      display_name: "mkh.manesh",
      email: "mkh.manesh@gmail.com",
      avatar_url: "",
    },
    role: EUserPermissions.ADMIN,
    is_active: true,
    ...overrides,
  }) as unknown as RowData;

// The table cells size themselves from these classes: a fixed width would stop the table from shrinking,
// so every cell uses a max width instead.
const classesOf = (element: HTMLElement) => element.className.split(/\s+/);

describe("member table cells", () => {
  beforeEach(() => {
    state.isAdmin = false;
  });

  it("caps the name cell at a max width instead of a fixed width", () => {
    const { container } = render(
      <NameColumn
        rowData={row()}
        workspaceSlug="test"
        isAdmin={false}
        currentUser={undefined}
        setRemoveMemberModal={() => undefined}
      />
    );

    const nameBox = container.querySelector<HTMLElement>(".flex.items-center.justify-between");
    expect(nameBox).not.toBeNull();
    expect(classesOf(nameBox!)).toContain("max-w-72");
    expect(classesOf(nameBox!)).not.toContain("w-72");
    expect(screen.getByText("mo kh")).toBeTruthy();
  });

  it("shows the role of a member who cannot edit it, capped at a max width", () => {
    const { container } = render(
      <AccountTypeColumn rowData={row({ role: EUserPermissions.MEMBER })} workspaceSlug="test" />
    );

    const roleBox = screen.getByText("Member").parentElement as HTMLElement;
    expect(roleBox).toBe(container.firstElementChild);
    expect(classesOf(roleBox)).toContain("max-w-32");
    expect(classesOf(roleBox)).not.toContain("w-32");
  });

  it("caps the suspended badge at a max width", () => {
    const { container } = render(<AccountTypeColumn rowData={row({ is_active: false })} workspaceSlug="test" />);

    const badgeBox = container.firstElementChild as HTMLElement;
    expect(screen.getByText("Suspended")).toBeTruthy();
    expect(classesOf(badgeBox)).toContain("max-w-32");
    expect(classesOf(badgeBox)).not.toContain("w-32");
  });
});
