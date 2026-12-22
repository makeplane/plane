/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/env", () => ({ env: { API_BASE_URL: "http://api.test" } }));

const { UserService } = await import("@/services/user.service");

describe("UserService.isWorkspaceMember", () => {
  const service = new UserService();
  const get = vi.spyOn(service, "get");

  beforeEach(() => {
    get.mockReset();
  });

  it("is true only when the API names the member row", async () => {
    get.mockResolvedValue({ data: { id: "member-1" } } as never);
    await expect(service.isWorkspaceMember("c=1", "my-ws")).resolves.toBe(true);
    expect(get).toHaveBeenCalledWith("/api/workspaces/my-ws/workspace-members/me/", { headers: { Cookie: "c=1" } });
  });

  it("is false for the empty row the API returns to a non-member", async () => {
    get.mockResolvedValue({ data: { id: null, role: null } } as never);
    await expect(service.isWorkspaceMember("c=1", "my-ws")).resolves.toBe(false);
  });

  it.each(["", "..", "a/b", "a?b", "a#b", "a%2f", undefined])(
    "is false for the slug %j without asking",
    async (slug) => {
      await expect(service.isWorkspaceMember("c=1", slug as string)).resolves.toBe(false);
      expect(get).not.toHaveBeenCalled();
    }
  );
});
