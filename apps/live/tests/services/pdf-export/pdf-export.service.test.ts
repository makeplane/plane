/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Effect } from "effect";
import { PDFParse } from "pdf-parse";
import sharp from "sharp";
import { afterEach, describe, expect, it, vi } from "vitest";
import { getBinaryDataFromDocumentEditorHTMLString } from "@plane/editor/server";
import type { getPageService } from "@/services/page/handler";
import type { PdfExportService as TPdfExportService } from "@/services/pdf-export/pdf-export.service";

const mocks = vi.hoisted(() => ({ fetchPublicImage: vi.fn(), getPageService: vi.fn() }));
// Buffers starting with this marker "re-encode" to a 12 MiB result, so the 30 MiB budget can be tested cheaply.
const FAKE_IMAGE = Buffer.from("FAKE-IMAGE");
vi.mock("sharp", async (importOriginal) => {
  const actual = (await importOriginal()) as { default: (...args: unknown[]) => unknown };
  const wrapped = (input: unknown, ...rest: unknown[]) => {
    if (Buffer.isBuffer(input) && input.subarray(0, FAKE_IMAGE.length).equals(FAKE_IMAGE)) {
      const chain: Record<string, unknown> = {};
      for (const name of ["rotate", "flatten", "resize", "jpeg"]) chain[name] = () => chain;
      chain.toBuffer = async () => Buffer.alloc(12 * 1024 * 1024);
      return chain;
    }
    return actual.default(input, ...rest);
  };
  return { default: wrapped };
});
vi.mock("@/env", () => ({ env: { API_BASE_URL: "http://api.test" } }));
vi.mock("@/lib/public-image-fetch", () => ({ fetchPublicImage: mocks.fetchPublicImage }));
vi.mock("@/services/page/handler", () => ({ getPageService: mocks.getPageService }));

const { exportToPdf, PdfExportService } = await import("@/services/pdf-export/pdf-export.service");

const ASSET_ID = "22222222-2222-4222-8222-222222222222";
const EXTERNAL = "https://images.example.com/a.png";

const withService = <A, E>(use: (service: TPdfExportService) => Effect.Effect<A, E>) =>
  Effect.runPromise(Effect.provide(Effect.flatMap(PdfExportService, use), PdfExportService.Default));

const png = () =>
  sharp({ create: { width: 4, height: 4, channels: 3, background: "#0f0" } })
    .png()
    .toBuffer();

afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

describe("PdfExportService page content", () => {
  it("renders the body and literal stored name of an HTML-only page", async () => {
    const pageService = {
      fetchDescriptionBinary: vi.fn().mockResolvedValue(Buffer.alloc(0)),
      fetchDetails: vi.fn().mockResolvedValue({ description_html: "<p>Legacy body</p>", name: "R&D <draft>" }),
    } satisfies Partial<ReturnType<typeof getPageService>>;
    mocks.getPageService.mockReturnValue(pageService);

    const { pdfBuffer } = await Effect.runPromise(
      exportToPdf({ pageId: "page-1", workspaceSlug: "ws", cookie: "", requestId: "req-1" }).pipe(
        Effect.provide(PdfExportService.Default)
      )
    );

    expect(pageService.fetchDetails).toHaveBeenCalledExactlyOnceWith("page-1");
    const parser = new PDFParse(new Uint8Array(pdfBuffer));
    try {
      const { text } = await parser.getText();
      expect(text).toContain("Legacy body");
      expect(text).toContain("R&D <draft>");
    } finally {
      await parser.destroy();
    }
  });

  it("decodes nonempty binary content without fetching page details", async () => {
    const binary = Buffer.from(getBinaryDataFromDocumentEditorHTMLString("<p>Binary body</p>", "Binary title"));
    const pageService = {
      fetchDescriptionBinary: vi.fn().mockResolvedValue(binary),
      fetchDetails: vi.fn(),
    } satisfies Partial<ReturnType<typeof getPageService>>;

    const content = await withService((service) => service.fetchPageContent(pageService as never, "page-1", "req-1"));

    expect(pageService.fetchDetails).not.toHaveBeenCalled();
    expect(content.contentJSON).toMatchObject({
      type: "doc",
      content: [{ type: "paragraph", content: [{ type: "text", text: "Binary body" }] }],
    });
    expect(content.titleHTML).toBe("Binary title");
  });
});

describe("PdfExportService images", () => {
  it("collects uploaded assets and external URLs, but not inline data", async () => {
    const sources = await withService((service) =>
      Effect.succeed(
        service.extractImageSources({
          type: "doc",
          content: [
            { type: "imageComponent", attrs: { src: ASSET_ID } },
            { type: "image", attrs: { src: EXTERNAL } },
            { type: "image", attrs: { src: "data:image/png;base64,AA==" } },
          ],
        })
      )
    );
    expect(sources).toEqual([ASSET_ID, EXTERNAL]);
  });

  it("downloads external URLs only through the public-address guard", async () => {
    const image = await png();
    mocks.fetchPublicImage.mockResolvedValue(image);
    const fetchSpy = vi.fn(async () => new Response(image));
    vi.stubGlobal("fetch", fetchSpy);
    const pageService = { resolveImageAssetUrl: vi.fn(async () => "http://storage.internal:9000/presigned") };

    const resolved = await withService((service) =>
      service.processImages(pageService as never, "ws", "project-1", [ASSET_ID, EXTERNAL], "req-1")
    );

    expect(mocks.fetchPublicImage).toHaveBeenCalledWith(EXTERNAL);
    // the API decides an uploaded asset's URL, so it keeps the plain fetch
    expect(fetchSpy).toHaveBeenCalledWith("http://storage.internal:9000/presigned");
    expect(fetchSpy).not.toHaveBeenCalledWith(EXTERNAL);
    expect(pageService.resolveImageAssetUrl).toHaveBeenCalledTimes(1);
    expect(resolved[ASSET_ID]).toMatch(/^data:image\/jpeg;base64,/);
    expect(resolved[EXTERNAL]).toMatch(/^data:image\/jpeg;base64,/);
  });

  it("leaves out an external image the guard refuses", async () => {
    mocks.fetchPublicImage.mockRejectedValue(new Error("not public"));

    const resolved = await withService((service) =>
      service.processImages({} as never, "ws", undefined, [EXTERNAL], "req-1")
    );

    expect(resolved).toEqual({});
  });

  it("processes at most 50 images per export", async () => {
    mocks.fetchPublicImage.mockResolvedValue(await png());
    const urls = Array.from({ length: 80 }, (_, i) => `https://images.example.com/${i}.png`);

    const resolved = await withService((service) => service.processImages({} as never, "ws", undefined, urls, "req-1"));

    expect(mocks.fetchPublicImage).toHaveBeenCalledTimes(50);
    expect(Object.keys(resolved)).toHaveLength(50);
  });

  it("refuses an uploaded asset larger than 10 MB", async () => {
    // a valid image followed by padding, so only the size limit can refuse it
    const oversized = Buffer.concat([await png(), Buffer.alloc(11 * 1024 * 1024)]);
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(oversized))
    );
    const pageService = { resolveImageAssetUrl: vi.fn(async () => "http://storage.internal:9000/presigned") };

    const resolved = await withService((service) =>
      service.processImages(pageService as never, "ws", "project-1", [ASSET_ID], "req-1")
    );

    expect(resolved).toEqual({});
  });

  it("stops adding images once the total exceeds 30 MiB", async () => {
    mocks.fetchPublicImage.mockResolvedValue(FAKE_IMAGE);
    const urls = Array.from({ length: 3 }, (_, i) => `https://images.example.com/${i}.png`);

    const resolved = await withService((service) => service.processImages({} as never, "ws", undefined, urls, "req-1"));

    // 12 + 12 MiB fit, the third would reach 36 MiB
    expect(Object.keys(resolved)).toHaveLength(2);
  });

  it("bounds the asset URL lookups by the image deadline", async () => {
    vi.useFakeTimers();
    try {
      const pageService = { resolveImageAssetUrl: vi.fn(() => new Promise<string>(() => {})) };
      const pending = withService((service) =>
        service.processImages(pageService as never, "ws", "project-1", [ASSET_ID], "req-1")
      );
      await vi.advanceTimersByTimeAsync(31_000);
      await expect(pending).resolves.toEqual({});
    } finally {
      vi.useRealTimers();
    }
  });
});
