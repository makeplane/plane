/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// Entry point of the worker thread started by render-in-worker.ts; built as its own file (tsdown.config.ts).
import { parentPort, workerData } from "node:worker_threads";
import { renderPlaneDocToPdfBuffer } from "./plane-pdf-exporter";
import type { PDFExportOptions, TipTapDocument } from "./types";

const { doc, options } = workerData as { doc: TipTapDocument; options: PDFExportOptions };

parentPort?.postMessage(await renderPlaneDocToPdfBuffer(doc, options));
