/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Effect } from "effect";
import sharp from "sharp";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PdfExportService as TPdfExportService } from "@/services/pdf-export/pdf-export.service";

const mocks = vi.hoisted(() => ({
  fetchPublicImage: vi.fn(),
  sharpInput: vi.fn(),
  activeEncodes: 0,
  maxActiveEncodes: 0,
}));
// Buffers starting with this marker "re-encode" to a 12 MiB result, so the 30 MiB budget can be tested cheaply.
const FAKE_IMAGE = Buffer.from("FAKE-IMAGE");
vi.mock("sharp", async (importOriginal) => {
  const actual = (await importOriginal()) as { default: (...args: unknown[]) => unknown };
  const wrapped = (input: unknown, ...rest: unknown[]) => {
    mocks.sharpInput(input);
    if (Buffer.isBuffer(input) && input.subarray(0, FAKE_IMAGE.length).equals(FAKE_IMAGE)) {
      const chain: Record<string, unknown> = {};
      for (const name of ["rotate", "flatten", "resize", "jpeg"]) chain[name] = () => chain;
      chain.toBuffer = async () => {
        mocks.maxActiveEncodes = Math.max(mocks.maxActiveEncodes, ++mocks.activeEncodes);
        await new Promise((resolve) => setTimeout(resolve, 5));
        mocks.activeEncodes -= 1;
        return Buffer.alloc(12 * 1024 * 1024);
      };
      return chain;
    }
    return actual.default(input, ...rest);
  };
  return { default: wrapped };
});
vi.mock("@/env", () => ({ env: { API_BASE_URL: "http://api.test" } }));
vi.mock("@/lib/public-image-fetch", () => ({ fetchPublicImage: mocks.fetchPublicImage }));

const { PdfExportService } = await import("@/services/pdf-export/pdf-export.service");

const ASSET_ID = "22222222-2222-4222-8222-222222222222";
const EXTERNAL = "https://images.example.com/a.png";

const withService = <A>(use: (service: TPdfExportService) => Effect.Effect<A>) =>
  Effect.runPromise(Effect.provide(Effect.flatMap(PdfExportService, use), PdfExportService.Default));

const png = (width = 4, height = 4) =>
  sharp({ create: { width, height, channels: 3, background: "#0f0" } })
    .png()
    .toBuffer();

const inlinePng = (image: Buffer) => `data:image/png;base64,${image.toString("base64")}`;

afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

describe("PdfExportService images", () => {
  it("collects uploaded assets, external URLs and inline PNG and JPEG data, but no other inline data", async () => {
    const sources = await withService((service) =>
      Effect.succeed(
        service.extractImageSources({
          type: "doc",
          content: [
            { type: "imageComponent", attrs: { src: ASSET_ID } },
            { type: "image", attrs: { src: EXTERNAL } },
            { type: "image", attrs: { src: "data:image/png;base64,AA==" } },
            { type: "imageComponent", attrs: { src: "data:image/jpeg;base64,AA==" } },
            { type: "image", attrs: { src: "data:image/svg+xml;base64,AA==" } },
          ],
        })
      )
    );
    expect(sources).toEqual([ASSET_ID, EXTERNAL, "data:image/png;base64,AA==", "data:image/jpeg;base64,AA=="]);
  });

  it("re-encodes inline images without looking them up as assets", async () => {
    const inline = inlinePng(await png());
    const pageService = { resolveImageAssetUrl: vi.fn() };

    const resolved = await withService((service) =>
      service.processImages(pageService as never, "ws", "project-1", [inline], "req-1")
    );

    expect(resolved[inline]).toMatch(/^data:image\/jpeg;base64,/);
    expect(pageService.resolveImageAssetUrl).not.toHaveBeenCalled();
  });

  it("leaves out an inline image larger than 10 MB", async () => {
    const image = await png();
    const inline = inlinePng(image);
    // a valid image followed by padding, so only the size limit can refuse it
    const oversized = inlinePng(Buffer.concat([image, Buffer.alloc(11 * 1024 * 1024)]));

    const resolved = await withService((service) =>
      service.processImages({} as never, "ws", undefined, [inline, oversized], "req-1")
    );

    expect(Object.keys(resolved)).toEqual([inline]);
  });

  it("leaves out an image over 40 megapixels", async () => {
    const atLimit = "https://images.example.com/at-limit.png";
    const overLimit = "https://images.example.com/over-limit.png";
    const images = new Map([
      [atLimit, await png(8000, 5000)],
      [overLimit, await png(8000, 5001)],
    ]);
    mocks.fetchPublicImage.mockImplementation(async (url: string) => images.get(url));

    const resolved = await withService((service) =>
      service.processImages({} as never, "ws", undefined, [atLimit, overLimit], "req-1")
    );

    expect(Object.keys(resolved)).toEqual([atLimit]);
  });

  it("retries a failed download, but not an image it cannot process", async () => {
    const flaky = "https://images.example.com/flaky.png";
    const broken = "https://images.example.com/broken.png";
    const image = await png();
    const notAnImage = Buffer.from("not an image");
    const calls: string[] = [];
    mocks.fetchPublicImage.mockImplementation(async (url: string) => {
      calls.push(url);
      if (url === broken) return notAnImage;
      if (calls.filter((call) => call === flaky).length === 1) throw new Error("connection reset");
      return image;
    });

    const resolved = await withService((service) =>
      service.processImages({} as never, "ws", undefined, [flaky, broken], "req-1")
    );

    expect(Object.keys(resolved)).toEqual([flaky]);
    expect(calls.toSorted()).toEqual([broken, flaky, flaky]);
    expect(mocks.sharpInput.mock.calls.filter(([input]) => input === notAnImage)).toHaveLength(1);
  });

  it("re-encodes at most two images at a time across exports", async () => {
    mocks.maxActiveEncodes = 0;
    mocks.fetchPublicImage.mockResolvedValue(FAKE_IMAGE);
    const urls = Array.from({ length: 4 }, (_, i) => `https://images.example.com/${i}.png`);
    const runExport = () =>
      withService((service) => service.processImages({} as never, "ws", undefined, urls, "req-1"));

    await Promise.all([runExport(), runExport()]);

    expect(mocks.maxActiveEncodes).toBe(2);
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
