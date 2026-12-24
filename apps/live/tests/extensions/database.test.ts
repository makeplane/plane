/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Hocuspocus } from "@hocuspocus/server";
import * as Y from "yjs";
import { beforeEach, expect, it, vi } from "vitest";

const service = vi.hoisted(() => ({ fetchDescriptionBinary: vi.fn(), updateDescriptionBinary: vi.fn() }));
vi.mock("@/services/page/handler", () => ({ getPageService: () => service }));
vi.mock("@/services/user.service", () => ({ UserService: vi.fn() }));
vi.mock("@/redis", () => ({ redisManager: {} }));
vi.mock("@plane/editor/server", () => ({
  getAllDocumentFormatsFromDocumentEditorBinaryData: (binary: Uint8Array) => {
    const document = new Y.Doc();
    Y.applyUpdate(document, binary);
    return { contentBinaryEncoded: document.getText("body").toJSON(), contentHTML: "", contentJSON: {} };
  },
}));
vi.mock("@/utils/broadcast-error", () => ({ broadcastError: vi.fn() }));

import { Database } from "@/extensions/database";
import { drainCollaborationServer } from "@/lib/drain-server";
import { AppError } from "@/lib/errors";

beforeEach(() => {
  service.fetchDescriptionBinary.mockReset().mockResolvedValue(Y.encodeStateAsUpdate(new Y.Doc()));
  service.updateDescriptionBinary.mockReset();
});

const open = async () => {
  const server = new Hocuspocus({ quiet: true, debounce: 10, extensions: [new Database()] });
  const page = await server.openDirectConnection("page", { documentType: "project_page" });
  const document = page.document!;
  const type = (value: string) => {
    document.getText("body").insert(document.getText("body").length, value);
    server.storeDocumentHooks(document, { document, documentName: "page", instance: server, context: {} } as never);
  };

  return { server, page, type };
};

it("saves everything with the next edit after the API refused a save", async () => {
  service.updateDescriptionBinary.mockRejectedValueOnce(new AppError("Page is locked", { statusCode: 400 }));
  const { server, page, type } = await open();

  type("while locked");
  await vi.waitFor(() => expect(service.updateDescriptionBinary).toHaveBeenCalledOnce());
  type(", after");

  await vi.waitFor(() =>
    expect(service.updateDescriptionBinary).toHaveBeenLastCalledWith(
      "page",
      expect.objectContaining({ description_binary: "while locked, after" })
    )
  );
  await page.disconnect();
  await expect(drainCollaborationServer(server, 1000)).resolves.toBeUndefined();
});

it("still reports a page that could not be saved during shutdown", async () => {
  service.updateDescriptionBinary.mockRejectedValue(new AppError("API is down", { statusCode: 503 }));
  const { server, type } = await open();

  type("unsaved");

  await expect(drainCollaborationServer(server, 1000)).rejects.toThrow("Failed to persist 1 document(s)");
});
