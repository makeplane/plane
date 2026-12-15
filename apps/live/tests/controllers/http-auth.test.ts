/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { AddressInfo } from "node:net";
import type { Server } from "node:http";
import { Effect, Layer } from "effect";
import express from "express";
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { registerController } from "@plane/decorators";

const SECRET = "test-live-secret";
const PAGE_ID = "11111111-1111-4111-8111-111111111111";

const mocks = vi.hoisted(() => ({ currentUser: vi.fn(), isWorkspaceMember: vi.fn(), exportToPdf: vi.fn() }));

vi.mock("@/env", () => ({ env: { LIVE_SERVER_SECRET_KEY: "test-live-secret", API_BASE_URL: "http://api.test" } }));
vi.mock("@/services/user.service", () => ({
  UserService: class {
    currentUser = mocks.currentUser;
    isWorkspaceMember = mocks.isWorkspaceMember;
  },
}));
vi.mock("@/services/pdf-export", () => ({
  exportToPdf: mocks.exportToPdf,
  PdfExportService: { Default: Layer.empty },
}));

const { DocumentController } = await import("@/controllers/document.controller");
const { PdfExportController } = await import("@/controllers/pdf-export.controller");
const { AppError } = await import("@/lib/errors");

let server: Server;
let baseUrl: string;

beforeAll(async () => {
  const app = express();
  app.use(express.json());
  const router = express.Router();
  registerController(router, DocumentController);
  registerController(router, PdfExportController);
  app.use("/live", router);
  server = app.listen(0);
  await new Promise((resolve) => server.once("listening", resolve));
  baseUrl = `http://127.0.0.1:${(server.address() as AddressInfo).port}/live`;
});

afterAll(() => new Promise((resolve) => server.close(resolve)));

beforeEach(() => vi.clearAllMocks());

const post = (path: string, body: unknown, headers: Record<string, string> = {}) =>
  fetch(`${baseUrl}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...headers },
    body: JSON.stringify(body),
  });

describe("POST /convert-document/", () => {
  const body = { description_html: "<p>hello</p>", variant: "rich" };

  it("refuses a request without the server secret", async () => {
    expect((await post("/convert-document/", body)).status).toBe(401);
  });

  it.each(["wrong", "x".repeat(SECRET.length), ""])("refuses the secret %j", async (key) => {
    expect((await post("/convert-document/", body, { "live-server-secret-key": key })).status).toBe(401);
  });

  it("converts the document for the API's secret", async () => {
    const response = await post("/convert-document/", body, { "live-server-secret-key": SECRET });
    expect(response.status).toBe(200);
    expect(await response.json()).toHaveProperty("description_binary");
  });
});

describe("POST /pdf-export/", () => {
  const body = { pageId: PAGE_ID, workspaceSlug: "ws" };
  const asUser = { Cookie: "session-id=abc" };

  beforeEach(() => {
    mocks.currentUser.mockResolvedValue({ id: "user-1" });
    mocks.isWorkspaceMember.mockResolvedValue(true);
    mocks.exportToPdf.mockReturnValue(
      Effect.succeed({ pdfBuffer: Buffer.from("%PDF-1.4"), outputFileName: "page.pdf", pageId: PAGE_ID })
    );
  });

  it("refuses a request without a session cookie before asking the API", async () => {
    expect((await post("/pdf-export/", body)).status).toBe(401);
    expect(mocks.currentUser).not.toHaveBeenCalled();
    expect(mocks.exportToPdf).not.toHaveBeenCalled();
  });

  it("checks the session, then the workspace membership, then exports", async () => {
    const response = await post("/pdf-export/", body, asUser);

    expect(response.status).toBe(200);
    expect(mocks.currentUser).toHaveBeenCalledWith("session-id=abc");
    expect(mocks.isWorkspaceMember).toHaveBeenCalledWith("session-id=abc", "ws");
    expect(mocks.currentUser.mock.invocationCallOrder[0]).toBeLessThan(
      mocks.isWorkspaceMember.mock.invocationCallOrder[0]
    );
    expect(mocks.exportToPdf).toHaveBeenCalledOnce();
  });

  it.each([
    [401, 401],
    [403, 401],
    [500, 500],
    [undefined, 500],
  ])("answers a session check failing with %s as %s", async (apiStatus, expected) => {
    mocks.currentUser.mockRejectedValue(new AppError("no", { statusCode: apiStatus }));

    const response = await post("/pdf-export/", body, asUser);

    expect(response.status).toBe(expected);
    expect(mocks.isWorkspaceMember).not.toHaveBeenCalled();
    expect(mocks.exportToPdf).not.toHaveBeenCalled();
  });

  it("refuses a session that names no user", async () => {
    mocks.currentUser.mockResolvedValue({});
    expect((await post("/pdf-export/", body, asUser)).status).toBe(401);
    expect(mocks.exportToPdf).not.toHaveBeenCalled();
  });

  it("refuses a user who is not a member of the workspace", async () => {
    mocks.isWorkspaceMember.mockResolvedValue(false);
    expect((await post("/pdf-export/", body, asUser)).status).toBe(403);
    expect(mocks.exportToPdf).not.toHaveBeenCalled();
  });

  it("answers 500 when membership cannot be checked", async () => {
    mocks.isWorkspaceMember.mockRejectedValue(new AppError("down", { statusCode: 502 }));
    expect((await post("/pdf-export/", body, asUser)).status).toBe(500);
    expect(mocks.exportToPdf).not.toHaveBeenCalled();
  });
});
