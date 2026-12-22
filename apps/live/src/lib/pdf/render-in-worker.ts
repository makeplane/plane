/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Worker } from "node:worker_threads";
import type { PDFExportOptions, TipTapDocument } from "./types";

/**
 * Renders a PDF in a worker thread. Layout is synchronous and can take a long time for a large document, so it must
 * not run on the server's event loop. Aborting the signal stops the worker.
 */
export const renderPdfInWorker = (
  doc: TipTapDocument,
  options: PDFExportOptions,
  signal: AbortSignal,
  workerUrl: URL = new URL("./render-worker.mjs", import.meta.url)
): Promise<Buffer> =>
  new Promise((resolve, reject) => {
    signal.throwIfAborted();
    const worker = new Worker(workerUrl, { workerData: { doc, options } });
    const stop = () => void worker.terminate();
    signal.addEventListener("abort", stop, { once: true });
    worker.once("message", (pdf: Uint8Array) => {
      resolve(Buffer.from(pdf));
      stop();
    });
    worker.once("error", reject);
    // Settles the promise when the worker ends without a result; a no-op after resolve or reject.
    worker.once("exit", (code) => {
      signal.removeEventListener("abort", stop);
      reject(new Error(`PDF render worker exited with code ${code}`));
    });
  });
