/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Connection, Hocuspocus } from "@hocuspocus/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TitleUpdateManager } from "@/extensions/title-update/title-update-manager";
import { REDIS_TRANSACTION_ORIGIN } from "@/lib/yjs/redis-origin";
import type { HocusPocusServerContext } from "@/types";

const updatePageProperties = vi.fn().mockResolvedValue({});
const getPageService = vi.hoisted(() => vi.fn());
vi.mock("@/services/user.service", () => ({ UserService: vi.fn() }));
vi.mock("@/services/page/handler", () => ({ getPageService }));
// the built editor package is not needed to exercise title routing
vi.mock("@plane/editor/server", () => ({
  TITLE_EDITOR_EXTENSIONS: [],
  createRealtimeEvent: vi.fn(),
  extractTextFromHTML: (html: string) => html,
  generateTitleProsemirrorJson: vi.fn(),
}));
vi.mock("@/redis", () => ({ redisManager: {} }));
vi.mock("@tiptap/core", () => ({ getSchema: vi.fn() }));
vi.mock("@tiptap/y-tiptap", () => ({ prosemirrorJSONToYDoc: vi.fn() }));

import { TitleSyncExtension } from "@/extensions/title-sync";

const ctx = (userId: string) =>
  ({ userId, documentType: "project_page", cookie: `c-${userId}` }) as HocusPocusServerContext;

describe("title saves use the editing connection's credential", () => {
  afterEach(() => vi.clearAllMocks());

  it("saves with the context passed to scheduleUpdate, not the first loader's", async () => {
    getPageService.mockReturnValue({ updatePageProperties });
    const manager = new TitleUpdateManager("page", 0);
    manager.scheduleUpdate("renamed", ctx("editor"));
    await manager.forceSave();
    expect(getPageService).toHaveBeenCalledWith("project_page", expect.objectContaining({ userId: "editor" }));
  });

  it("saves a title refused on an archived page once the page is restored, without another rename", async () => {
    getPageService.mockReturnValue({ updatePageProperties });
    const ext = new TitleSyncExtension();
    const manager = new TitleUpdateManager("page", 0);
    (ext as any).titleUpdateManagers.set("page", manager);
    // The page was archived before the title save ran, and another change to it arrives while it still is
    updatePageProperties.mockRejectedValueOnce(new Error("archived")).mockRejectedValueOnce(new Error("archived"));
    manager.scheduleUpdate("renamed", ctx("editor"));
    await expect(manager.forceSave()).rejects.toThrow("was not saved");
    await ext.retryRefusedTitle("page");
    expect(updatePageProperties).toHaveBeenCalledTimes(2);

    // Restored: Django announces it, and the name catches up with the title in the editor
    await ext.retryRefusedTitle("page");
    expect(updatePageProperties).toHaveBeenCalledTimes(3);
    expect(updatePageProperties).toHaveBeenLastCalledWith(
      "page",
      expect.objectContaining({ data: { name: "renamed" } })
    );
    expect(getPageService).toHaveBeenLastCalledWith("project_page", expect.objectContaining({ userId: "editor" }));

    // Saved, so later changes to the page send nothing
    await ext.retryRefusedTitle("page");
    expect(updatePageProperties).toHaveBeenCalledTimes(3);
  });

  it("drops a refused title when a newer one is written", async () => {
    getPageService.mockReturnValue({ updatePageProperties });
    const ext = new TitleSyncExtension();
    const manager = new TitleUpdateManager("page", 0);
    (ext as any).titleUpdateManagers.set("page", manager);
    updatePageProperties.mockRejectedValueOnce(new Error("locked"));
    manager.scheduleUpdate("first", ctx("editor"));
    await expect(manager.forceSave()).rejects.toThrow("was not saved");

    manager.scheduleUpdate("second", ctx("editor"));
    await ext.retryRefusedTitle("page");
    await manager.forceSave();

    expect(updatePageProperties.mock.calls.map(([, { data }]) => data.name)).toEqual(["first", "second"]);
  });

  const change = (origin: unknown) => {
    const ext = new TitleSyncExtension() as any;
    const scheduleUpdate = vi.fn();
    ext.titleUpdateManagers.set("page", { scheduleUpdate });
    ext.handleTitleChange("page", [{ currentTarget: { toJSON: () => "<p>t</p>" }, transaction: { origin } }]);
    return scheduleUpdate;
  };

  it("schedules the save with the originating connection's context", () => {
    const connection = Object.create(Connection.prototype) as Connection;
    Object.defineProperty(connection, "context", { value: ctx("writer") });
    expect(change(connection)).toHaveBeenCalledWith(expect.any(String), expect.objectContaining({ userId: "writer" }));
  });

  it("does not save changes relayed from another replica or of unknown origin", () => {
    expect(change(REDIS_TRANSACTION_ORIGIN)).not.toHaveBeenCalled();
    expect(change(null)).not.toHaveBeenCalled();
  });
});

describe("title save on document unload", () => {
  afterEach(() => vi.clearAllMocks());

  it("keeps the document loaded when the title save fails and saves it on the next unload", async () => {
    const saveTitle = vi.fn().mockRejectedValue(new Error("api down"));
    getPageService.mockReturnValue({ updatePageProperties: saveTitle });
    const ext = new TitleSyncExtension();
    const server = new Hocuspocus({ quiet: true, extensions: [ext] });

    const direct = await server.openDirectConnection("page", ctx("editor"));
    const document = server.documents.get("page")!;
    (ext as any).titleUpdateManagers.get("page").scheduleUpdate("renamed", ctx("editor"));
    await direct.disconnect();
    await server.unloadDocument(document);

    expect(server.documents.has("page")).toBe(true);

    saveTitle.mockResolvedValue({});
    await server.unloadDocument(document);

    expect(server.documents.has("page")).toBe(false);
    expect(saveTitle).toHaveBeenLastCalledWith("page", expect.objectContaining({ data: { name: "renamed" } }));
  });

  it("unloads an idle document once the background title retry succeeds", async () => {
    const saveTitle = vi.fn().mockRejectedValue(new Error("api down"));
    getPageService.mockReturnValue({ updatePageProperties: saveTitle });
    const ext = new TitleSyncExtension();
    const server = new Hocuspocus({ quiet: true, extensions: [ext] });

    const direct = await server.openDirectConnection("page", ctx("editor"));
    const document = server.documents.get("page")!;
    (ext as any).titleUpdateManagers.get("page").scheduleUpdate("renamed", ctx("editor"));
    await direct.disconnect();
    await server.unloadDocument(document);
    expect(server.documents.has("page")).toBe(true);

    // Django announces the page changed, and the refused title is saved again
    saveTitle.mockResolvedValue({});
    await ext.retryRefusedTitle("page");

    await vi.waitFor(() => expect(server.documents.has("page")).toBe(false));
  });
});
