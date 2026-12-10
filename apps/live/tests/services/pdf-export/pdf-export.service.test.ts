/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Effect } from "effect";
import sharp from "sharp";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PdfExportService as TPdfExportService } from "@/services/pdf-export/pdf-export.service";

const mocks = vi.hoisted(() => ({ fetchPublicImage: vi.fn() }));
vi.mock("@/env", () => ({ env: { API_BASE_URL: "http://api.test" } }));
vi.mock("@/lib/public-image-fetch", () => ({ fetchPublicImage: mocks.fetchPublicImage }));

const { PdfExportService } = await import("@/services/pdf-export/pdf-export.service");

const ASSET_ID = "22222222-2222-4222-8222-222222222222";
const EXTERNAL = "https://images.example.com/a.png";

const withService = <A>(use: (service: TPdfExportService) => Effect.Effect<A>) =>
  Effect.runPromise(Effect.provide(Effect.flatMap(PdfExportService, use), PdfExportService.Default));

const png = () =>
  sharp({ create: { width: 4, height: 4, channels: 3, background: "#0f0" } })
    .png()
    .toBuffer();

afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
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
});
