/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { createServer } from "node:http";
import type { Server } from "node:http";
import type { AddressInfo } from "node:net";
import { Effect, Layer } from "effect";
import express from "express";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import { registerController } from "@plane/decorators";

// A stand-in for the Plane API, answering as Django does: 401 for a bad session, and an empty row (200) from
// workspace-members/me/ when the user is not a member.
const api = vi.hoisted(() => ({ port: 0 }));
vi.mock("@/env", () => ({
  env: {
    LIVE_SERVER_SECRET_KEY: "s",
    get API_BASE_URL() {
      return `http://127.0.0.1:${api.port}`;
    },
  },
}));
const exportToPdf = vi.hoisted(() => vi.fn());
vi.mock("@/services/pdf-export", () => ({ exportToPdf, PdfExportService: { Default: Layer.empty } }));

const { PdfExportController } = await import("@/controllers/pdf-export.controller");

let apiServer: Server;
let liveServer: Server;
let liveUrl: string;

beforeAll(async () => {
  apiServer = createServer((req, res) => {
    const signedIn = req.headers.cookie === "session-id=good";
    res.setHeader("Content-Type", "application/json");
    if (!signedIn) {
      res.statusCode = 401;
      return res.end(JSON.stringify({ detail: "Authentication credentials were not provided." }));
    }
    if (req.url === "/api/users/me/") return res.end(JSON.stringify({ id: "user-1" }));
    if (req.url === "/api/workspaces/mine/workspace-members/me/") return res.end(JSON.stringify({ id: "m-1" }));
    return res.end(JSON.stringify({ id: null, role: null }));
  });
  await new Promise<void>((resolve) => apiServer.listen(0, "127.0.0.1", resolve));
  api.port = (apiServer.address() as AddressInfo).port;

  const app = express();
  app.use(express.json());
  const router = express.Router();
  registerController(router, PdfExportController);
  app.use("/live", router);
  liveServer = app.listen(0);
  await new Promise((resolve) => liveServer.once("listening", resolve));
  liveUrl = `http://127.0.0.1:${(liveServer.address() as AddressInfo).port}/live/pdf-export/`;
});

afterAll(async () => {
  await new Promise((resolve) => liveServer.close(resolve));
  await new Promise((resolve) => apiServer.close(resolve));
});

const exportAs = (cookie: string, workspaceSlug: string) =>
  fetch(liveUrl, {
    method: "POST",
    headers: { "Content-Type": "application/json", Cookie: cookie },
    body: JSON.stringify({
      pageId: "11111111-1111-4111-8111-111111111111",
      workspaceSlug,
      projectId: "33333333-3333-4333-8333-333333333333",
    }),
  });

describe("POST /pdf-export/ against the API's answers", () => {
  it("refuses a cookie the API does not accept", async () => {
    expect((await exportAs("x=1", "mine")).status).toBe(401);
  });

  it("refuses a signed-in user outside the workspace", async () => {
    expect((await exportAs("session-id=good", "theirs")).status).toBe(403);
  });

  it("exports for a member of the workspace", async () => {
    exportToPdf.mockReturnValue(Effect.succeed({ pdfBuffer: Buffer.from("%PDF"), outputFileName: "p.pdf" }));
    expect((await exportAs("session-id=good", "mine")).status).toBe(200);
    expect(exportToPdf).toHaveBeenCalledOnce();
  });
});
