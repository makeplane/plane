/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { EventEmitter, once } from "node:events";
import { HocuspocusProvider } from "@hocuspocus/provider";
import { Hocuspocus } from "@hocuspocus/server";
import { WebSocketServer } from "ws";
import * as Y from "yjs";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

// The page as Django sees it; each user is known by their cookie.
const django = vi.hoisted(() => ({
  body: "",
  stored: undefined as Uint8Array | undefined,
  savedBy: [] as string[],
  attempts: 0,
  frozen: false,
  down: false,
  lockedUntil: 0,
  refused: new Set<string>(),
  guests: new Set<string>(),
  projects: new Map<string, string>(),
}));
const broadcastError = vi.hoisted(() => vi.fn());

vi.mock("@/services/user.service", () => ({
  UserService: class {
    currentUser = (cookie: string) => Promise.resolve({ id: cookie, display_name: "U" });
    getPageAccess = (cookie: string) => {
      if (django.down) return Promise.reject(new AppError("down", { statusCode: 503 }));
      if (django.refused.has(cookie)) return Promise.reject(new AppError("refused", { statusCode: 404 }));
      const project_id = django.projects.get(cookie) ?? "p";
      return Promise.resolve({ project_id, read_only: django.guests.has(cookie), frozen: django.frozen });
    };
  },
}));
vi.mock("@/services/page/handler", () => ({
  getPageService: (_type: string, { cookie, projectId }: { cookie: string; projectId: string }) => ({
    fetchDescriptionBinary: () => Promise.resolve(django.stored ?? Y.encodeStateAsUpdate(new Y.Doc())),
    updateDescriptionBinary: (_page: string, { description_binary }: { description_binary: Uint8Array }) => {
      django.attempts += 1;
      if (django.down) return Promise.reject(new AppError("down", { statusCode: 503 }));
      const mayEdit = !django.frozen && !django.refused.has(cookie) && !django.guests.has(cookie);
      if (!mayEdit || projectId !== (django.projects.get(cookie) ?? "p"))
        return Promise.reject(new AppError("refused", { statusCode: 400 }));
      const page = new Y.Doc();
      Y.applyUpdate(page, description_binary);
      django.body = page.getText("body").toJSON();
      django.stored = description_binary;
      django.savedBy.push(cookie);
      return Promise.resolve();
    },
  }),
}));
vi.mock("@/redis", () => ({ redisManager: { getClient: () => ({ options: {} }) } }));
vi.mock("@hocuspocus/extension-redis", () => ({
  // Like the real one: one server at a time saves a page, any other save is skipped without a word, and the lock is only
  // given back after a successful save or when it expires after a second.
  Redis: class {
    priority = 1000;
    pub = {};
    sub = Object.assign(
      new EventEmitter().on("messageBuffer", () => {}),
      {
        status: "ready",
        subscribe: () => Promise.resolve(),
        unsubscribe: () => Promise.resolve(),
      }
    );
    redlock = { settings: {} };
    async onConfigure() {}
    async onDestroy() {}
    async onStoreDocument() {
      if (Date.now() < django.lockedUntil) throw new Error("");
      django.lockedUntil = Date.now() + 1000;
    }
    async afterStoreDocument() {
      django.lockedUntil = 0;
    }
  },
}));
vi.mock("@/utils/broadcast-error", () => ({ broadcastError }));
vi.mock("@plane/editor/server", () => ({
  getAllDocumentFormatsFromDocumentEditorBinaryData: (binary: Uint8Array) => ({ contentBinaryEncoded: binary }),
}));

import { Database } from "@/extensions/database";
import { PageAccess } from "@/extensions/page-access";
import { Redis } from "@/extensions/redis";
import { onAuthenticate } from "@/lib/auth";
import { drainCollaborationServer } from "@/lib/drain-server";
import { AppError } from "@/lib/errors";
import { failedSaves, KEEP_UNSAVED_MS } from "@/lib/failed-saves";

const PAGE_ID = "11111111-1111-4111-8111-111111111111";

let server: Hocuspocus;
let pageAccess: PageAccess;
let sockets: WebSocketServer;
let providers: HocuspocusProvider[];

beforeEach(async () => {
  Object.assign(django, {
    body: "",
    stored: undefined,
    savedBy: [],
    attempts: 0,
    frozen: false,
    down: false,
    lockedUntil: 0,
  });
  django.refused.clear();
  django.guests.clear();
  django.projects.clear();
  broadcastError.mockReset();
  providers = [];
  pageAccess = new PageAccess();
  const extensions = [new Redis(), new Database(), pageAccess];
  server = new Hocuspocus({ quiet: true, debounce: 300, onAuthenticate, extensions });
  sockets = new WebSocketServer({ host: "127.0.0.1", port: 0 });
  sockets.on("connection", (ws, request) => server.handleConnection(ws, request));
  await once(sockets, "listening");
});

afterEach(async () => {
  vi.useRealTimers();
  server.documents.clear(); // ends the retries of pages that a test leaves unsaved
  for (const provider of providers) provider.destroy();
  for (const client of sockets.clients) client.terminate();
  await new Promise((resolve) => sockets.close(resolve));
});

const open = async (user: string) => {
  const { port } = sockets.address() as { port: number };
  const provider = new HocuspocusProvider({
    url: `ws://127.0.0.1:${port}/?documentType=project_page&workspaceSlug=ws`,
    name: PAGE_ID,
    token: JSON.stringify({ id: user, cookie: user }),
  });
  providers.push(provider);
  await vi.waitFor(() => expect(provider.isSynced).toBe(true));
  const text = provider.document.getText("body");
  return {
    read: () => text.toJSON(),
    type: async (value: string) => {
      text.insert(text.length, value);
      await vi.waitFor(() => expect(onServer()).toBe(text.toJSON()));
    },
    leave: () => provider.destroy(),
  };
};
const onServer = () => server.documents.get(PAGE_ID)?.getText("body").toJSON();
/** Django's message to the live server after it changed the page. */
const announce = () => pageAccess.refreshDocument(server, PAGE_ID);
const failed = (attempts = 1) => vi.waitFor(() => expect(django.attempts).toBe(attempts));
const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
// Resolves once a save of the page was skipped. The test holds the other server's lock until then and gives it back
// itself, so a slow run cannot let the lock expire before the save meets it.
const skippedSave = () =>
  vi.waitFor(() => expect(failedSaves.get(server.documents.get(PAGE_ID)!)?.skipped).toBe(true), 4000);

/** Someone edits, the save is refused, and the last connection closes. */
const leaveUnsaved = async (user: string, refuse: () => void) => {
  const editor = await open(user);
  await editor.type("unsaved");
  refuse();
  editor.leave();
  await failed();
  await vi.waitFor(() => expect(server.documents.get(PAGE_ID)?.getConnectionsCount()).toBe(0));
  await pause(50);
};

it("shows and saves an edit made just before a lock to whoever opens the page after the unlock", async () => {
  await leaveUnsaved("member", () => (django.frozen = true));
  expect(django.body).toBe("");

  django.frozen = false;
  const fresh = await open("owner");

  expect(fresh.read()).toBe("unsaved");
  await vi.waitFor(() => expect(django.body).toBe("unsaved"));
  expect(django.savedBy).toEqual(["owner"]);
});

it("saves the edit when the unlock is announced, with nobody on the page, and then unloads the page", async () => {
  await leaveUnsaved("member", () => (django.frozen = true));

  django.frozen = false;
  await announce();

  expect(django.body).toBe("unsaved");
  await vi.waitFor(() => expect(server.documents.size).toBe(0));
});

it("saves the edit by itself once the API answers again", async () => {
  await leaveUnsaved("member", () => (django.down = true));

  django.down = false;

  await vi.waitFor(() => expect(django.body).toBe("unsaved"), 4000);
  await vi.waitFor(() => expect(server.documents.size).toBe(0));
});

it("saves the edit of someone who may no longer edit through the next editor who opens the page", async () => {
  await leaveUnsaved("member", () => django.refused.add("member"));

  django.guests.add("guest");
  await open("guest");
  await pause(100);
  expect(django.body).toBe("");
  await open("owner");

  await vi.waitFor(() => expect(django.body).toBe("unsaved"));
  expect(django.savedBy).toEqual(["owner"]);
});

it("saves through someone on the page who may still edit it, without another edit", async () => {
  await open("lowered");
  await open("owner");
  const member = await open("member");
  await member.type("unsaved");
  django.refused.add("member");
  django.guests.add("lowered");

  await vi.waitFor(() => expect(django.body).toBe("unsaved"), 4000);
  expect(django.savedBy).toEqual(["owner"]);
});

it("tells the people on the page once that saving failed", async () => {
  const member = await open("member");
  await member.type("one");
  django.down = true;
  await failed();
  await member.type(" two");
  await failed(2);

  expect(broadcastError).toHaveBeenCalledOnce();
});

it("unloads the page a day after the last person left when it still cannot be saved", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  await leaveUnsaved("member", () => (django.frozen = true));

  vi.setSystemTime(Date.now() + KEEP_UNSAVED_MS);

  await vi.waitFor(() => expect(server.documents.size).toBe(0), 4000);
});

it("keeps the page for a day after the last person left, also when they came and went between two retries", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  await leaveUnsaved("member", () => (django.frozen = true));

  vi.setSystemTime(Date.now() + KEEP_UNSAVED_MS - 60_000);
  const visitor = await open("owner");
  expect(visitor.read()).toBe("unsaved");
  visitor.leave();
  await vi.waitFor(() => expect(server.documents.get(PAGE_ID)?.getConnectionsCount()).toBe(0));

  // A day after the first failed save: the next retry finds nobody on the page
  vi.setSystemTime(Date.now() + 2 * 60_000);
  await vi.waitFor(() => expect(django.attempts).toBe(2), 4000);
  await pause(50);
  expect(onServer()).toBe("unsaved");
});

it("tries once more to save the page when the server shuts down", async () => {
  await leaveUnsaved("member", () => (django.down = true));

  django.down = false;
  await expect(drainCollaborationServer(server, 1000)).resolves.toBeUndefined();

  expect(django.body).toBe("unsaved");
});

it("saves the page later when another server was saving it", async () => {
  const member = await open("member");
  await member.type("unsaved");
  django.lockedUntil = Infinity;
  member.leave();
  await skippedSave();
  expect(django.attempts).toBe(0);
  django.lockedUntil = 0;

  await vi.waitFor(() => expect(django.body).toBe("unsaved"), 4000);
  expect(broadcastError).not.toHaveBeenCalled();
  await vi.waitFor(() => expect(server.documents.size).toBe(0));
});

it("saves a skipped save in the name of whoever made the changes", async () => {
  await open("owner");
  const member = await open("member");
  django.lockedUntil = Infinity;
  await member.type("unsaved");
  await skippedSave();
  django.lockedUntil = 0;

  await vi.waitFor(() => expect(django.savedBy).toEqual(["member"]), 4000);
});

it("still tells the people on the page when saving fails after a skipped save", async () => {
  const member = await open("member");
  django.lockedUntil = Infinity;
  await member.type("unsaved");
  await skippedSave();
  expect(broadcastError).not.toHaveBeenCalled();

  django.down = true;
  django.lockedUntil = 0;
  await vi.waitFor(() => expect(django.attempts).toBeGreaterThan(0), 4000);

  await vi.waitFor(() => expect(broadcastError).toHaveBeenCalledTimes(1));
});

it("waits for another server's save of the page when the server shuts down", async () => {
  const member = await open("member");
  await member.type("unsaved");
  django.lockedUntil = Date.now() + 500;

  await expect(drainCollaborationServer(server, 5000)).resolves.toBeUndefined();

  expect(django.body).toBe("unsaved");
});

it("saves what someone wrote before they lost access when another server was saving the page", async () => {
  const member = await open("member");
  await open("owner");
  await member.type("unsaved");
  django.lockedUntil = Date.now() + 1000;
  django.refused.add("member");
  await announce();
  expect(django.attempts).toBe(0);

  await vi.waitFor(() => expect(django.body).toBe("unsaved"), 4000);
  expect(django.savedBy).toEqual(["owner"]);
});

it("saves through the project that lets a viewer edit now", async () => {
  django.guests.add("member");
  const member = await open("member");
  django.guests.delete("member");
  django.projects.set("member", "q");
  await announce();

  await member.type("edit");

  await vi.waitFor(() => expect(django.body).toBe("edit"));
});
