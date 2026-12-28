/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Connection, Document, Hocuspocus } from "@hocuspocus/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { XmlElement, XmlText } from "yjs";
import { TitleUpdateManager } from "@/extensions/title-update/title-update-manager";
import { REDIS_TRANSACTION_ORIGIN } from "@/lib/yjs/redis-origin";
import type { HocusPocusServerContext } from "@/types";

const updatePageProperties = vi.fn().mockResolvedValue({});
const getPageService = vi.hoisted(() => vi.fn());
vi.mock("@/services/page/handler", () => ({ getPageService }));
vi.mock("@/redis", () => ({ redisManager: {} }));

import { TitleSyncExtension } from "@/extensions/title-sync";

const ctx = (userId: string) =>
  ({ userId, documentType: "project_page", cookie: `c-${userId}` }) as HocusPocusServerContext;

describe("title saves use the editing connection's credential", () => {
  afterEach(() => {
    vi.clearAllMocks();
    vi.restoreAllMocks();
  });

  it("saves with the context passed to scheduleUpdate, not the first loader's", async () => {
    getPageService.mockReturnValue({ updatePageProperties });
    const manager = new TitleUpdateManager("page", 0);
    manager.scheduleUpdate("renamed", ctx("editor"));
    await manager.forceSave();
    expect(getPageService).toHaveBeenCalledWith("project_page", expect.objectContaining({ userId: "editor" }));
  });

  const change = async (origin: unknown, title = "New title") => {
    const ext = new TitleSyncExtension();
    const document = new Document("page");
    const heading = new XmlElement("heading");
    const text = new XmlText();
    heading.insert(0, [text]);
    document.getXmlFragment("title").insert(0, [heading]);

    const scheduleUpdate = vi.spyOn(TitleUpdateManager.prototype, "scheduleUpdate").mockImplementation(() => {});
    await ext.afterLoadDocument({ document, documentName: "page", context: ctx("loader"), instance: new Hocuspocus() });
    document.transact(() => text.insert(0, title), origin);
    await ext.afterUnloadDocument({ documentName: "page", document });
    document.destroy();
    return scheduleUpdate;
  };

  it.each(["R&D", "Design <draft> v2"])(
    "schedules the literal title %s with the originating context",
    async (title) => {
      const connection = Object.create(Connection.prototype) as Connection;
      const writer = ctx("writer");
      Object.defineProperty(connection, "context", { value: writer });
      expect(await change(connection, title)).toHaveBeenCalledWith(title, writer);
    }
  );

  it("does not save changes relayed from another replica or of unknown origin", async () => {
    expect(await change(REDIS_TRANSACTION_ORIGIN)).not.toHaveBeenCalled();
    expect(await change(null)).not.toHaveBeenCalled();
  });
});
