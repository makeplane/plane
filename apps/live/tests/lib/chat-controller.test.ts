/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ currentUser: vi.fn(), add: vi.fn(() => vi.fn()) }));

vi.mock("@/env", () => ({ env: { CORS_ALLOWED_ORIGINS: "http://localhost:3000" } }));
vi.mock("@/services/user.service", () => ({
  UserService: class {
    currentUser = mocks.currentUser;
  },
}));
vi.mock("@/lib/chat-hub", () => ({ chatHub: { add: mocks.add } }));

const { ChatController } = await import("@/controllers/chat.controller");

const socket = () => ({ readyState: 1, send: vi.fn(), close: vi.fn(), ping: vi.fn(), on: vi.fn() });
const request = (origin = "http://localhost:3000") => ({ headers: { origin, host: "localhost:3100", cookie: "s=1" } });
const connect = (ws: ReturnType<typeof socket>, req: ReturnType<typeof request>) =>
  new ChatController().handleConnection(ws as never, req as never);

describe("ChatController", () => {
  beforeEach(() => vi.clearAllMocks());

  it("closes with 1008 when the session cookie is rejected", async () => {
    mocks.currentUser.mockRejectedValue(new Error("401"));
    const ws = socket();

    await connect(ws, request());

    expect(ws.close).toHaveBeenCalledWith(1008, expect.any(String));
    expect(mocks.add).not.toHaveBeenCalled();
  });

  it("closes with 1008 for a foreign origin without asking the API", async () => {
    const ws = socket();

    await connect(ws, request("https://evil.example"));

    expect(ws.close).toHaveBeenCalledWith(1008, expect.any(String));
    expect(mocks.currentUser).not.toHaveBeenCalled();
  });

  it("registers the socket under the signed in user", async () => {
    mocks.currentUser.mockResolvedValue({ id: "u1" });
    const ws = socket();

    await connect(ws, request());

    expect(mocks.add).toHaveBeenCalledWith("u1", ws);
    // tells the browser that nothing published from now on will be missed
    expect(ws.send).toHaveBeenCalledWith(JSON.stringify({ type: "ready" }));
  });
});
