/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { RouterStore } from "./router.store";

describe("RouterStore.userId", () => {
  it("is the user of the profile page in the route", () => {
    const router = new RouterStore();
    router.setQuery({ workspaceSlug: "acme", userId: "from-route" });

    expect(router.userId).toBe("from-route");
  });

  it("is empty on a page with no user in the route", () => {
    const router = new RouterStore();
    router.setQuery({ workspaceSlug: "acme" });

    expect(router.userId).toBeUndefined();
  });

  it("is the user a view embeds in another page, such as the Home My work tab", () => {
    const router = new RouterStore();
    router.setQuery({ workspaceSlug: "acme" });

    router.setEmbeddedUserId("me");
    expect(router.userId).toBe("me");

    router.setEmbeddedUserId(undefined);
    expect(router.userId).toBeUndefined();
  });

  it("prefers the route when both are there", () => {
    const router = new RouterStore();
    router.setQuery({ userId: "from-route" });
    router.setEmbeddedUserId("me");

    expect(router.userId).toBe("from-route");
  });
});
