/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { gzipSync } from "node:zlib";
import { Effect } from "effect";
import { PDFParse } from "pdf-parse";
import sharp from "sharp";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { PdfExportService as TPdfExportService } from "@/services/pdf-export/pdf-export.service";

const mocks = vi.hoisted(() => ({
  fetchPublicImage: vi.fn(),
  sharpInput: vi.fn(),
  encode: vi.fn<(timeoutSeconds?: number) => Promise<Buffer>>(),
  activeEncodes: 0,
  maxActiveEncodes: 0,
}));
// Buffers starting with this marker are "re-encoded" by mocks.encode, which gets the timeout sharp was given.
const FAKE_IMAGE = Buffer.from("FAKE-IMAGE");
vi.mock("sharp", async (importOriginal) => {
  const actual = (await importOriginal()) as { default: typeof sharp };
  const wrapped = (input: unknown, ...rest: unknown[]) => {
    mocks.sharpInput(input);
    if (Buffer.isBuffer(input) && input.subarray(0, FAKE_IMAGE.length).equals(FAKE_IMAGE)) {
      const chain: Record<string, unknown> = {};
      let timeoutSeconds: number | undefined;
      for (const name of ["rotate", "flatten", "resize", "jpeg"]) chain[name] = () => chain;
      chain.timeout = (options: { seconds: number }) => {
        timeoutSeconds = options.seconds;
        return chain;
      };
      chain.toBuffer = () => mocks.encode(timeoutSeconds);
      return chain;
    }
    return (actual.default as (...args: unknown[]) => unknown)(input, ...rest);
  };
  return { default: Object.assign(wrapped, { block: actual.default.block }) };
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

const externalUrls = (count: number) => Array.from({ length: count }, (_, i) => `https://images.example.com/${i}.png`);

const exportImages = (sources: string[], pageService: object = {}) =>
  withService((service) => service.processImages(pageService as never, "ws", "project-1", sources, "req-1"));

beforeEach(() => {
  // a 12 MiB result, so the 30 MiB budget can be tested cheaply
  mocks.encode.mockImplementation(async () => {
    mocks.maxActiveEncodes = Math.max(mocks.maxActiveEncodes, ++mocks.activeEncodes);
    await new Promise((resolve) => setTimeout(resolve, 5));
    mocks.activeEncodes -= 1;
    return Buffer.alloc(12 * 1024 * 1024);
  });
});

afterEach(() => {
  vi.useRealTimers();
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

  describe("in the exported PDF", () => {
    // Exports a page whose only image is linked from `src`, and counts the images drawn in the PDF.
    const exportPage = async (src: string) => {
      const doc = {
        type: "doc" as const,
        content: [
          { type: "paragraph", content: [{ type: "text", text: "Page text" }] },
          { type: "image", attrs: { src } },
        ],
      };
      const resolvedImageUrls = await exportImages([src]);
      const pdf = await withService((service) =>
        service.renderPdf(doc, { resolvedImageUrls }, {}, "req-1").pipe(Effect.orDie)
      );
      const { text } = await new PDFParse(new Uint8Array(pdf)).getText();
      return { text, drawn: pdf.toString("latin1").split("/Subtype /Image").length - 1 };
    };

    it.each(["png", "jpeg", "webp", "gif"] as const)("draws a linked %s image", async (format) => {
      const image = sharp({ create: { width: 4, height: 4, channels: 3, background: "#0f0" } }).toFormat(format);
      mocks.fetchPublicImage.mockResolvedValue(await image.toBuffer());

      const { text, drawn } = await exportPage(`https://images.example.com/a.${format}`);

      expect(drawn).toBe(1);
      expect(text).toContain("Page text");
      expect(text).not.toContain("[Image");
    });

    const SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><circle r="9"/></svg>';
    it.each([
      ["https://images.example.com/a.svg", Buffer.from(SVG)],
      ["https://images.example.com/named-as.png", Buffer.from(`<?xml version="1.0"?>${SVG}`)],
      ["https://images.example.com/compressed.svgz", gzipSync(SVG)],
    ])("shows the placeholder for SVG linked as %s", async (src, svg) => {
      mocks.fetchPublicImage.mockResolvedValue(svg);

      const { text, drawn } = await exportPage(src);

      expect(drawn).toBe(0);
      expect(text).toContain("Page text");
      expect(text).toContain("[Image]");
    });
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

    await Promise.all([exportImages(externalUrls(4)), exportImages(externalUrls(4))]);

    expect(mocks.maxActiveEncodes).toBe(2);
  });

  describe("re-encodes that outlast their time", () => {
    // Each started re-encode runs until its entry here is called, whatever timeout it was given.
    let finish: Array<() => void>;

    beforeEach(() => {
      vi.useFakeTimers();
      finish = [];
      mocks.fetchPublicImage.mockResolvedValue(FAKE_IMAGE);
      mocks.encode.mockImplementation(
        () => new Promise((resolve) => finish.push(() => resolve(Buffer.from("re-encoded"))))
      );
    });

    afterEach(async () => {
      // give the shared slots back
      finish.forEach((done) => done());
      await vi.advanceTimersByTimeAsync(60_000);
      finish.forEach((done) => done());
      await vi.advanceTimersByTimeAsync(1);
    });

    it("keep a third image queued until one of them finishes", async () => {
      const pending = exportImages(externalUrls(3));

      await vi.advanceTimersByTimeAsync(20_000);
      expect(finish).toHaveLength(2);

      finish[0]();
      await vi.advanceTimersByTimeAsync(1);
      expect(finish).toHaveLength(3);

      finish.forEach((done) => done());
      await vi.advanceTimersByTimeAsync(1);
      expect(Object.keys(await pending)).toHaveLength(3);
    });

    it("keep their slots after their export reached its deadline", async () => {
      // two are running and one is queued when the export gives up
      const expired = exportImages(externalUrls(3));
      await vi.advanceTimersByTimeAsync(31_000);
      await expect(expired).resolves.toEqual({});

      const next = exportImages(externalUrls(1));
      await vi.advanceTimersByTimeAsync(1_000);
      expect(finish).toHaveLength(2);

      finish[0]();
      finish[1]();
      await vi.advanceTimersByTimeAsync(1);
      // the next export's image, and not the one the expired export left queued
      expect(finish).toHaveLength(3);

      finish[2]();
      await vi.advanceTimersByTimeAsync(1);
      expect(Object.keys(await next)).toHaveLength(1);
    });
  });

  it("has sharp end a re-encode after 8 seconds, which frees its slot", async () => {
    vi.useFakeTimers();
    mocks.fetchPublicImage.mockResolvedValue(FAKE_IMAGE);
    mocks.encode.mockImplementation(
      (timeoutSeconds) =>
        new Promise((_resolve, reject) => {
          if (timeoutSeconds) setTimeout(() => reject(new Error("timeout")), timeoutSeconds * 1000);
        })
    );

    const pending = exportImages(externalUrls(3));

    await vi.advanceTimersByTimeAsync(7_900);
    expect(mocks.encode).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(200);
    expect(mocks.encode).toHaveBeenCalledTimes(3);
    await vi.advanceTimersByTimeAsync(8_000);
    await expect(pending).resolves.toEqual({});
  });

  it("stops an asset download that timed out before it tries again", async () => {
    vi.useFakeTimers();
    let started = 0;
    let open = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn((_url: string, init?: RequestInit) => {
        started += 1;
        open += 1;
        return new Promise((_resolve, reject) => {
          init?.signal?.addEventListener("abort", () => {
            open -= 1;
            reject(new Error("aborted"));
          });
        });
      })
    );
    const pageService = { resolveImageAssetUrl: vi.fn(async () => "http://storage.internal:9000/presigned") };

    const pending = exportImages([ASSET_ID], pageService);

    await vi.advanceTimersByTimeAsync(8_500);
    expect({ started, open }).toEqual({ started: 2, open: 1 });
    await vi.advanceTimersByTimeAsync(8_000);
    expect({ started, open }).toEqual({ started: 2, open: 0 });
    await expect(pending).resolves.toEqual({});
  });

  it("looks up no more asset URLs once the image deadline has passed", async () => {
    vi.useFakeTimers();
    const pageService = {
      resolveImageAssetUrl: vi.fn(() => new Promise((resolve) => setTimeout(() => resolve(null), 20_000))),
    };

    const pending = exportImages(["asset-1", "asset-2", "asset-3", "asset-4"], pageService);

    await vi.advanceTimersByTimeAsync(100_000);
    await expect(pending).resolves.toEqual({});
    // at 0 s and 20 s; the deadline is at 30 s
    expect(pageService.resolveImageAssetUrl).toHaveBeenCalledTimes(2);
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
    expect(fetchSpy).toHaveBeenCalledWith("http://storage.internal:9000/presigned", expect.anything());
    expect(fetchSpy).toHaveBeenCalledTimes(1);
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
