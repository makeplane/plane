/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { renderPdfInWorker } from "@/lib/pdf/render-in-worker";
import type { TipTapDocument } from "@/lib/pdf/types";

// stand-ins for the built worker file
const worker = (code: string) => new URL(`data:text/javascript,${encodeURIComponent(code)}`);
const doc: TipTapDocument = { type: "doc", content: [] };

describe("renderPdfInWorker", () => {
  it("returns what the worker renders", async () => {
    const url = worker(
      `import { parentPort } from "node:worker_threads"; parentPort.postMessage(Buffer.from("%PDF"));`
    );
    const pdf = await renderPdfInWorker(doc, {}, new AbortController().signal, url);
    expect(pdf.toString()).toBe("%PDF");
  });

  it("keeps the event loop free and stops the worker when the signal aborts", async () => {
    let ticks = 0;
    const timer = setInterval(() => ticks++, 10);
    const render = renderPdfInWorker(doc, {}, AbortSignal.timeout(300), worker("for (;;) {}"));
    await expect(render).rejects.toThrow("exited");
    clearInterval(timer);
    expect(ticks).toBeGreaterThan(5);
  });
});
