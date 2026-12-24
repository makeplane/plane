/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { once } from "node:events";
import { HocuspocusProvider } from "@hocuspocus/provider";
import { Hocuspocus } from "@hocuspocus/server";
import { WebSocketServer } from "ws";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { currentUser, getPageAccess } = vi.hoisted(() => ({ currentUser: vi.fn(), getPageAccess: vi.fn() }));
vi.mock("@/services/user.service", () => ({
  UserService: class {
    currentUser = currentUser;
    getPageAccess = getPageAccess;
  },
}));
vi.mock("@/redis", () => ({ redisManager: {} }));
vi.mock("@plane/editor/lib", () => ({
  DocumentCollaborativeEvents: { lock: { client: "locked" }, unlock: { client: "unlocked" } },
}));

import { LOCKED_RECHECK_AFTER_MS, PageAccess } from "@/extensions/page-access";
import { onAuthenticate } from "@/lib/auth";
import { AppError } from "@/lib/errors";
import { beforeHandleMessage, onStateless } from "@/lib/stateless";

const PAGE_ID = "11111111-1111-4111-8111-111111111111";

// The page as Django sees it; each user is known by their cookie.
let frozen: boolean;
let guests: Set<string>;

describe("access of open page connections", () => {
  let server: Hocuspocus;
  let pageAccess: PageAccess;
  let sockets: WebSocketServer;
  let providers: HocuspocusProvider[];

  beforeEach(async () => {
    frozen = false;
    guests = new Set();
    providers = [];
    currentUser.mockReset().mockImplementation((cookie: string) => Promise.resolve({ id: cookie, display_name: "U" }));
    getPageAccess
      .mockReset()
      .mockImplementation((cookie: string) =>
        Promise.resolve({ project_id: "p", read_only: guests.has(cookie), frozen })
      );
    pageAccess = new PageAccess();
    server = new Hocuspocus({
      quiet: true,
      onAuthenticate,
      beforeHandleMessage,
      onStateless,
      extensions: [pageAccess],
    });
    sockets = new WebSocketServer({ host: "127.0.0.1", port: 0 });
    sockets.on("connection", (ws, request) => server.handleConnection(ws, request));
    await once(sockets, "listening");
  });

  afterEach(async () => {
    vi.useRealTimers();
    for (const provider of providers) provider.destroy();
    for (const client of sockets.clients) client.terminate();
    await new Promise((resolve) => sockets.close(resolve));
  });

  const open = async (user: string) => {
    const { port } = sockets.address() as { port: number };
    const heard: string[] = [];
    const provider = new HocuspocusProvider({
      url: `ws://127.0.0.1:${port}/?documentType=project_page&workspaceSlug=ws`,
      name: PAGE_ID,
      token: JSON.stringify({ id: user, cookie: user }),
      onStateless: ({ payload }) => heard.push(payload),
    });
    providers.push(provider);
    await vi.waitFor(() => expect(provider.isSynced).toBe(true));
    const text = provider.document.getText("body");
    return { provider, heard, type: (value: string) => text.insert(text.length, value), read: () => text.toJSON() };
  };

  const onServer = () => server.documents.get(PAGE_ID)!.getText("body").toJSON();
  const refresh = () => pageAccess.refreshDocument(server, PAGE_ID);
  // Resolves once the server has handled everything the client sent before it.
  const flushed = async (client: Awaited<ReturnType<typeof open>>) => {
    const received = vi.fn();
    client.provider.on("message", received);
    client.provider.forceSync();
    await vi.waitFor(() => expect(received).toHaveBeenCalled());
    client.provider.off("message", received);
    await new Promise((resolve) => setTimeout(resolve, 50));
  };

  it("does not apply edits to a page that is locked when it is opened", async () => {
    frozen = true;
    const member = await open("member");
    const viewer = await open("viewer");

    member.type("edit");
    await flushed(member);

    expect(onServer()).toBe("");
    expect(viewer.read()).toBe("");
  });

  it("stops applying edits on open connections once the page is locked", async () => {
    const member = await open("member");
    member.type("before");
    await vi.waitFor(() => expect(onServer()).toBe("before"));

    frozen = true;
    await refresh();
    member.type(" after");
    await flushed(member);

    expect(onServer()).toBe("before");
  });

  it("applies edits again after an unlock, including one sent just before the unlock arrived", async () => {
    frozen = true;
    const member = await open("member");
    const viewer = await open("viewer");
    member.type("early ");
    await flushed(member);
    expect(onServer()).toBe("");

    frozen = false;
    await refresh();
    member.type("late");

    await vi.waitFor(() => expect(onServer()).toBe("early late"));
    await vi.waitFor(() => expect(viewer.read()).toBe("early late"));
  });

  it("notices an unlock on the next edit when the unlock message never arrived", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    frozen = true;
    const member = await open("member");

    frozen = false;
    vi.setSystemTime(Date.now() + LOCKED_RECHECK_AFTER_MS);
    member.type("edit");

    await vi.waitFor(() => expect(onServer()).toBe("edit"));
  });

  it("checks a locked page at most once per interval, however many edits arrive", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    frozen = true;
    const member = await open("member");
    getPageAccess.mockClear();

    for (let round = 0; round < 3; round++) {
      vi.setSystemTime(Date.now() + LOCKED_RECHECK_AFTER_MS);
      for (let edit = 0; edit < 5; edit++) {
        member.type("x");
        // oxlint-disable-next-line no-await-in-loop -- each edit must arrive after the check before it has ended
        await flushed(member);
      }
    }

    expect(getPageAccess).toHaveBeenCalledTimes(3);
  });

  it("does not let anyone edit on an answer that a newer check is about to replace", async () => {
    frozen = true;
    const member = await open("member");
    const [connection] = server.documents.get(PAGE_ID)!.getConnections();
    const answers: ((access: object) => void)[] = [];
    getPageAccess.mockImplementation(() => new Promise((resolve) => answers.push(resolve)));

    const changes = [refresh(), refresh()];
    answers[0]({ project_id: "p", read_only: false, frozen: false });
    await vi.waitFor(() => expect(answers).toHaveLength(2));
    member.type("edit");
    expect(connection.readOnly).toBe(true);

    answers[1]({ project_id: "p", read_only: false, frozen: true });
    await Promise.all(changes);
    await flushed(member);
    expect(connection.readOnly).toBe(true);
    expect(onServer()).toBe("");
  });

  it("applies the latest state when the page is locked and unlocked in quick succession", async () => {
    const member = await open("member");
    let answer: (access: object) => void = vi.fn();
    getPageAccess.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));

    const locking = refresh();
    const unlocking = refresh();
    answer({ project_id: "p", read_only: false, frozen: true });
    await Promise.all([locking, unlocking]);

    expect(server.documents.get(PAGE_ID)!.getConnections()[0].readOnly).toBe(false);
    member.type("edit");
    await vi.waitFor(() => expect(onServer()).toBe("edit"));
  });

  it("applies a lock that arrives while a connection is still being set up", async () => {
    getPageAccess.mockImplementationOnce(async () => {
      frozen = true;
      await refresh();
      return { project_id: "p", read_only: false, frozen: false };
    });
    const member = await open("member");
    await vi.waitFor(() => expect(server.documents.get(PAGE_ID)!.getConnections()[0].readOnly).toBe(true));

    member.type("edit");
    await flushed(member);

    expect(onServer()).toBe("");
  });

  it("does not apply an edit sent while a connection still has to catch up with a lock", async () => {
    let answer: (access: object) => void = vi.fn();
    getPageAccess
      .mockImplementationOnce(async () => {
        await refresh();
        return { project_id: "p", read_only: false, frozen: false };
      })
      .mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    frozen = true;
    const { port } = sockets.address() as { port: number };
    const provider = new HocuspocusProvider({
      url: `ws://127.0.0.1:${port}/?documentType=project_page&workspaceSlug=ws`,
      name: PAGE_ID,
      token: JSON.stringify({ id: "member", cookie: "member" }),
    });
    providers.push(provider);
    provider.document.getText("body").insert(0, "early");
    await vi.waitFor(() => expect(getPageAccess).toHaveBeenCalledTimes(2));
    provider.document.getText("body").insert(0, "edit ");
    await new Promise((resolve) => setTimeout(resolve, 100));
    expect(onServer()).toBe("");

    answer({ project_id: "p", read_only: false, frozen: true });
    await vi.waitFor(() => expect(provider.isSynced).toBe(true));
    expect(onServer()).toBe("");
  });

  it.each([
    ["does not apply an edit sent while a lock is being checked", { read_only: false, frozen: true }, ""],
    ["applies an edit sent while a change is being checked once it may", { read_only: false, frozen: false }, "edit"],
    ["applies an edit sent while a change is being checked when the check fails", undefined, "edit"],
  ])("%s", async (_name, access, expected) => {
    const member = await open("member");
    let settle: () => void = vi.fn();
    getPageAccess.mockReturnValueOnce(
      new Promise((resolve, reject) => {
        settle = () =>
          access ? resolve({ project_id: "p", ...access }) : reject(new AppError("down", { statusCode: 503 }));
      })
    );

    const change = refresh();
    member.type("edit");
    await new Promise((resolve) => setTimeout(resolve, 100));
    expect(onServer()).toBe("");
    settle();
    await change;
    await flushed(member);

    expect(onServer()).toBe(expected);
  });

  it("keeps the current access when the check fails", async () => {
    const member = await open("member");
    getPageAccess.mockRejectedValue(new AppError("down", { statusCode: 503 }));
    await refresh();

    member.type("edit");

    await vi.waitFor(() => expect(onServer()).toBe("edit"));
  });

  it("relays lock and unlock from someone who may edit, but not from a guest", async () => {
    guests.add("guest");
    frozen = true;
    const owner = await open("owner");
    const guest = await open("guest");

    guest.provider.sendStateless("lock");
    await flushed(guest);
    expect(owner.heard).toEqual([]);

    owner.provider.sendStateless("unlock");
    await vi.waitFor(() => expect(guest.heard).toEqual(["unlocked"]));
  });

  it("keeps a guest read-only on a page that is not locked", async () => {
    guests.add("guest");
    const guest = await open("guest");
    getPageAccess.mockClear();

    guest.type("edit");
    await flushed(guest);

    expect(onServer()).toBe("");
    expect(getPageAccess).not.toHaveBeenCalled();
  });
});
