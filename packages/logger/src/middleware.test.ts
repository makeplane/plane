/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Request, Response } from "express";
import { afterEach, describe, expect, it, vi } from "vitest";
import { logger } from "./config";
import { loggerMiddleware } from "./middleware";

describe("loggerMiddleware", () => {
  afterEach(() => vi.restoreAllMocks());

  it("does not write credential headers to the log output", () => {
    const out: string[] = [];
    // winston's Console transport writes through console._stdout
    const stdout = (console as unknown as { _stdout: NodeJS.WriteStream })._stdout;
    vi.spyOn(stdout, "write").mockImplementation((chunk: string | Uint8Array) => {
      out.push(String(chunk));
      return true;
    });
    const req = {
      method: "GET",
      url: "/pdf-export",
      originalUrl: "/pdf-export",
      headers: {
        cookie: "session-id=SESSION_SECRET",
        authorization: "Bearer AUTH_SECRET",
        "x-api-key": "APIKEY_SECRET",
        "live-server-secret-key": "LIVE_SECRET",
        "user-agent": "vitest",
      },
    } as unknown as Request;
    const res = { statusCode: 200, end: () => undefined } as unknown as Response;

    loggerMiddleware(req, res, () => undefined);
    res.end();

    const logged = out.join("");
    expect(logged).toContain("/pdf-export");
    expect(logged).toContain("vitest");
    for (const secret of ["SESSION_SECRET", "AUTH_SECRET", "APIKEY_SECRET", "LIVE_SECRET"]) {
      expect(logged).not.toContain(secret);
    }
  });

  it("writes through the shared logger, so a transport added to it also gets request lines", () => {
    const log = vi.spyOn(logger, "log").mockReturnValue(logger);
    const req = { method: "GET", url: "/health", originalUrl: "/health", headers: {} } as unknown as Request;
    const res = { statusCode: 200, end: () => undefined } as unknown as Response;

    loggerMiddleware(req, res, () => undefined);
    res.end();

    expect(log).toHaveBeenCalledOnce();
  });
});
