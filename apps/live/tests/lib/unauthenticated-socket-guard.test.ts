/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { EventEmitter, once } from "node:events";
import { Hocuspocus, MessageType, OutgoingMessage } from "@hocuspocus/server";
import { WebSocket, WebSocketServer } from "ws";
import * as Y from "yjs";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CollaborationController } from "@/controllers/collaboration.controller";
import { guardUnauthenticatedSocket, WS_MAX_PAYLOAD_BYTES } from "@/lib/unauthenticated-socket-guard";
import type { HocusPocusServerContext } from "@/types";

const socket = () => Object.assign(new EventEmitter(), { close: vi.fn(), terminate: vi.fn() });
const guard = (ws: ReturnType<typeof socket>, connected = new Set<string>()) =>
  guardUnauthenticatedSocket(ws as never, (name) => connected.has(name), {
    maxBytes: 100,
    authenticatedMaxBytes: 1000,
    messageOverhead: 0,
    timeoutMs: 1000,
  });
const frame = (name: string, size = 0) =>
  Buffer.concat([new OutgoingMessage(name).writeStateless("").toUint8Array(), Buffer.alloc(size)]);

describe("guardUnauthenticatedSocket", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("closes a socket that sends more than the budget before authenticating", () => {
    const ws = socket();
    guard(ws);
    ws.emit("message", Buffer.alloc(60));
    expect(ws.close).not.toHaveBeenCalled();
    ws.emit("message", Buffer.alloc(60));
    expect(ws.close).toHaveBeenCalledOnce();
    expect(ws.terminate).toHaveBeenCalledOnce();
  });

  it("counts text frames toward the budget", () => {
    const ws = socket();
    guard(ws);
    ws.emit("message", "3");
    ws.emit("message", Buffer.alloc(60));
    ws.emit("message", Buffer.alloc(60));
    expect(ws.close).toHaveBeenCalledOnce();
  });

  it("stops listening once rejected", () => {
    const ws = socket();
    guard(ws);
    ws.emit("message", Buffer.alloc(200));
    expect(ws.listenerCount("message")).toBe(0);
  });

  it("closes a socket that never authenticates", () => {
    const ws = socket();
    guard(ws);
    vi.advanceTimersByTime(1001);
    expect(ws.close).toHaveBeenCalledOnce();
  });

  it("does not limit messages for a connected document", () => {
    const ws = socket();
    guard(ws, new Set(["page"]))();
    for (let i = 0; i < 10; i++) ws.emit("message", frame("page", 900));
    vi.advanceTimersByTime(5000);
    expect(ws.close).not.toHaveBeenCalled();
  });

  it("allows more once authenticated, but still closes a socket that keeps sending for unconnected documents", () => {
    const ws = socket();
    guard(ws, new Set(["page"]))();
    ws.emit("message", frame("other", 400));
    ws.emit("message", frame("another", 400));
    expect(ws.close).not.toHaveBeenCalled();
    ws.emit("message", frame("other", 400));
    expect(ws.close).toHaveBeenCalledOnce();
    expect(ws.terminate).toHaveBeenCalledOnce();
  });

  it("counts messages for a document again after its connection closes", () => {
    const ws = socket();
    const connected = new Set(["page"]);
    guard(ws, connected)();
    ws.emit("message", frame("page", 2000));
    connected.delete("page");
    expect(ws.close).not.toHaveBeenCalled();
    ws.emit("message", frame("page", 2000));
    expect(ws.close).toHaveBeenCalledOnce();
  });

  it("counts the cost of each queued message, not only its size", () => {
    const ws = socket();
    guardUnauthenticatedSocket(ws as never, () => false, { maxBytes: 100, messageOverhead: 30 });
    for (let i = 0; i < 2; i++) ws.emit("message", frame(`${i}`));
    expect(ws.close).not.toHaveBeenCalled();
    ws.emit("message", frame("2"));
    expect(ws.close).toHaveBeenCalledOnce();
  });

  it("counts a message it cannot read", () => {
    const ws = socket();
    guard(ws);
    expect(() => ws.emit("message", Buffer.alloc(0))).not.toThrow();
    ws.emit("message", Buffer.alloc(101, 0xff));
    expect(ws.close).toHaveBeenCalledOnce();
  });
});

describe("a collaboration socket", () => {
  let server: Hocuspocus;
  let sockets: WebSocketServer;
  let load: Promise<void>;

  beforeEach(async () => {
    load = Promise.resolve();
    server = new Hocuspocus({
      quiet: true,
      onAuthenticate: async ({ context }: { context: HocusPocusServerContext }) => context.markAuthenticated?.(),
      onLoadDocument: () => load,
    });
    const controller = new CollaborationController(server);
    sockets = new WebSocketServer({ host: "127.0.0.1", port: 0, maxPayload: WS_MAX_PAYLOAD_BYTES });
    sockets.on("connection", (ws, request) => controller.handleConnection(ws, request as never));
    await once(sockets, "listening");
  });

  afterEach(async () => {
    for (const client of sockets.clients) client.terminate();
    await new Promise((resolve) => sockets.close(resolve));
  });

  const connect = async () => {
    const ws = new WebSocket(`ws://127.0.0.1:${(sockets.address() as { port: number }).port}/`);
    await once(ws, "open");
    return ws;
  };
  // document name, Auth message, Token submessage, a one-letter token
  const authenticate = (ws: WebSocket) =>
    ws.send(Buffer.concat([new OutgoingMessage("page").toUint8Array(), Buffer.from([MessageType.Auth, 0, 1, 116])]));
  const isConnected = () => vi.waitFor(() => expect(server.documents.get("page")?.getConnectionsCount()).toBe(1));
  const update = (size: number) => {
    const document = new Y.Doc();
    document.getText("body").insert(0, "x".repeat(size));
    return new OutgoingMessage("page").createSyncMessage().writeUpdate(Y.encodeStateAsUpdate(document)).toUint8Array();
  };
  const body = () => server.documents.get("page")!.getText("body").length;

  it("closes when an authenticated client keeps sending for a document it has not opened", async () => {
    const ws = await connect();
    authenticate(ws);
    await isConnected();
    const closed = once(ws, "close");

    for (let i = 0; i < 4; i++) ws.send(frame("other", 9 * 1024 * 1024));

    await closed;
  });

  it("applies the largest cached copy a client may send while the page is still loading", async () => {
    let loaded: () => void = vi.fn();
    load = new Promise((resolve) => (loaded = resolve));
    const ws = await connect();
    authenticate(ws);
    await vi.waitFor(() => expect(server.loadingDocuments.has("page")).toBe(true));
    const size = WS_MAX_PAYLOAD_BYTES - 1024;

    ws.send(update(size));
    await new Promise((resolve) => ws.once("pong", resolve) && ws.ping());
    loaded();

    await vi.waitFor(() => expect(body()).toBe(size), { timeout: 5000 });
    expect(ws.readyState).toBe(WebSocket.OPEN);
  });

  it("stays open however much is sent to a connected page", async () => {
    const ws = await connect();
    authenticate(ws);
    await isConnected();
    const size = 9 * 1024 * 1024;

    for (let i = 1; i <= 4; i++) {
      ws.send(update(size));
      // oxlint-disable-next-line no-await-in-loop -- one large update at a time
      await vi.waitFor(() => expect(body()).toBe(size * i), { timeout: 5000 });
    }

    expect(ws.readyState).toBe(WebSocket.OPEN);
  });
});
