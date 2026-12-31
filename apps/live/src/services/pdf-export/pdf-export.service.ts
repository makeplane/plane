/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Duration, Effect } from "effect";
import sharp from "sharp";
import { getAllDocumentFormatsFromDocumentEditorBinaryData } from "@plane/editor/server";
import type { PDFExportMetadata, TipTapDocument } from "@/lib/pdf";
import { renderPlaneDocToPdfBuffer } from "@/lib/pdf";
import { INLINE_RASTER_IMAGE } from "@/lib/pdf/node-renderers";
import { fetchPublicImage } from "@/lib/public-image-fetch";
import { getPageService } from "@/services/page/handler";
import type { TDocumentTypes } from "@/types";
import {
  PdfContentFetchError,
  PdfGenerationError,
  PdfImageProcessingError,
  PdfTimeoutError,
} from "@/schema/pdf-export";
import { withTimeoutAndRetry, recoverWithDefault, tryAsync } from "./effect-utils";
import type { PdfExportInput, PdfExportResult, PageContent, MetadataResult } from "./types";

const IMAGE_CONCURRENCY = 4;
const IMAGE_TIMEOUT_MS = 8000;
const CONTENT_FETCH_TIMEOUT_MS = 7000;
const PDF_RENDER_TIMEOUT_MS = 15000;
const IMAGE_MAX_DIMENSION = 1200;
// Bounds on what one export may download and hold in memory; images past a bound render as placeholders.
const MAX_IMAGES = 50;
const MAX_IMAGE_DOWNLOAD_BYTES = 10 * 1024 * 1024;
const MAX_IMAGE_PIXELS = 40_000_000;
const MAX_TOTAL_IMAGE_BYTES = 30 * 1024 * 1024;
const IMAGES_DEADLINE_MS = 30_000;
// Shared by all exports, and leaves two of libuv's four default threads free for other work.
const encodeSlots = Effect.unsafeMakeSemaphore(2);

// Only bitmap images are drawn, as for inline data: an SVG renders as the placeholder.
sharp.block({ operation: ["VipsForeignLoadSvg"] });

type TipTapNode = {
  type: string;
  attrs?: Record<string, unknown>;
  content?: TipTapNode[];
};

type ImageDownload = (signal: AbortSignal) => Promise<Buffer>;

const isExternalUrl = (src: string) => /^https?:\/\//i.test(src);
const isInlineImage = (src: string) => INLINE_RASTER_IMAGE.test(src);

const readInlineImage = async (src: string): Promise<Buffer> => {
  const image = Buffer.from(src.slice(src.indexOf(",") + 1), "base64");
  if (image.length > MAX_IMAGE_DOWNLOAD_BYTES) throw new Error("Image is larger than 10 MB");
  return image;
};

// An uploaded asset's URL comes from the API (a presigned storage URL, which may be internal by design).
const downloadAsset = async (url: string, signal: AbortSignal): Promise<Buffer> => {
  const response = await fetch(url, { signal });
  if (!response.ok) throw new Error(`Image fetch returned ${response.status}`);
  const chunks: Uint8Array[] = [];
  let size = 0;
  for await (const chunk of response.body ?? []) {
    size += chunk.length;
    if (size > MAX_IMAGE_DOWNLOAD_BYTES) throw new Error("Image is larger than 10 MB");
    chunks.push(chunk);
  }
  return Buffer.concat(chunks);
};

/**
 * PDF Export Service
 */
export class PdfExportService extends Effect.Service<PdfExportService>()("PdfExportService", {
  sync: () => ({
    /**
     * Determines document type
     */
    getDocumentType: (_input: PdfExportInput): TDocumentTypes => {
      return "project_page";
    },

    /**
     * Extracts image sources (uploaded asset IDs, external URLs and inline PNG or JPEG data) from document content.
     */
    extractImageSources: (doc: TipTapNode): string[] => {
      const assetIds: string[] = [];

      const traverse = (node: TipTapNode) => {
        if ((node.type === "imageComponent" || node.type === "image") && node.attrs?.src) {
          const src = node.attrs.src as string;
          if (src && (!src.startsWith("data:") || isInlineImage(src))) {
            assetIds.push(src);
          }
        }
        if (node.content) {
          for (const child of node.content) {
            traverse(child);
          }
        }
      };

      traverse(doc);
      return [...new Set(assetIds)];
    },

    /**
     * Fetches page content (description binary) and parses it
     */
    fetchPageContent: (
      pageService: ReturnType<typeof getPageService>,
      pageId: string,
      requestId: string
    ): Effect.Effect<PageContent, PdfContentFetchError | PdfTimeoutError> =>
      Effect.gen(function* () {
        yield* Effect.logDebug("PDF_EXPORT: Fetching page content", { requestId, pageId });

        const descriptionBinary = yield* tryAsync(
          () => pageService.fetchDescriptionBinary(pageId),
          (cause) =>
            new PdfContentFetchError({
              message: "Failed to fetch page content",
              cause,
            })
        ).pipe(
          withTimeoutAndRetry("fetch page content", {
            timeoutMs: CONTENT_FETCH_TIMEOUT_MS,
            maxRetries: 3,
          })
        );

        if (!descriptionBinary) {
          return yield* Effect.fail(
            new PdfContentFetchError({
              message: "Page content not found",
            })
          );
        }

        const binaryData = new Uint8Array(descriptionBinary);
        const { contentJSON, titleHTML } = getAllDocumentFormatsFromDocumentEditorBinaryData(binaryData, true);

        return {
          contentJSON: contentJSON as TipTapDocument,
          titleHTML: titleHTML || null,
          descriptionBinary,
        };
      }),

    /**
     * Fetches user mentions for the page
     */
    fetchUserMentions: (
      pageService: ReturnType<typeof getPageService>,
      pageId: string,
      requestId: string
    ): Effect.Effect<MetadataResult> =>
      Effect.gen(function* () {
        yield* Effect.logDebug("PDF_EXPORT: Fetching user mentions", { requestId });

        const userMentionsRaw = yield* tryAsync(
          async () => {
            if (pageService.fetchUserMentions) {
              return await pageService.fetchUserMentions(pageId);
            }
            return [];
          },
          () => []
        ).pipe(recoverWithDefault([] as Array<{ id: string; display_name: string; avatar_url?: string }>));

        return {
          userMentions: userMentionsRaw.map((u) => ({
            id: u.id,
            display_name: u.display_name,
            avatar_url: u.avatar_url,
          })),
        };
      }),

    /**
     * Downloads images and re-encodes them as inline JPEG data for PDF embedding, keyed by their source.
     * Uploaded assets are fetched from the URL the API resolves; external URLs only through fetchPublicImage;
     * inline data is only re-encoded.
     */
    processImages: (
      pageService: ReturnType<typeof getPageService>,
      workspaceSlug: string,
      projectId: string | undefined,
      sources: string[],
      requestId: string
    ): Effect.Effect<Record<string, string>> =>
      Effect.gen(function* () {
        if (sources.length === 0) {
          return {};
        }

        yield* Effect.logDebug("PDF_EXPORT: Processing images", {
          requestId,
          count: sources.length,
        });

        const limited = sources.slice(0, MAX_IMAGES);
        const externalUrls = limited.filter(isExternalUrl);
        const inlineImages = limited.filter(isInlineImage);
        const assetIds = limited.filter((src) => !isExternalUrl(src) && !isInlineImage(src));

        // Filled as images finish, so a deadline keeps what is done.
        const resolved: Record<string, string> = {};
        let totalBytes = 0;

        // Process each image
        const processSingleImage = ([source, download]: [string, ImageDownload]) => {
          // Inline data is the whole image, so it is not logged.
          const assetId = isInlineImage(source) ? "inline image" : source;
          return Effect.gen(function* () {
            const imageBuffer = yield* tryAsync(
              download,
              (cause) =>
                new PdfImageProcessingError({
                  message: "Failed to fetch image",
                  assetId,
                  cause,
                })
            ).pipe(withTimeoutAndRetry(`fetch image ${assetId}`, { timeoutMs: IMAGE_TIMEOUT_MS, maxRetries: 1 }));

            const processedBuffer = yield* tryAsync(
              () =>
                sharp(imageBuffer, { limitInputPixels: MAX_IMAGE_PIXELS })
                  .rotate()
                  .flatten({ background: { r: 255, g: 255, b: 255 } })
                  .resize(IMAGE_MAX_DIMENSION, IMAGE_MAX_DIMENSION, { fit: "inside", withoutEnlargement: true })
                  .jpeg({ quality: 85 })
                  .timeout({ seconds: IMAGE_TIMEOUT_MS / 1000 })
                  .toBuffer(),
              (cause) =>
                new PdfImageProcessingError({
                  message: "Failed to process image",
                  assetId,
                  cause,
                })
            ).pipe(
              // Interrupting the wait would not stop sharp, so a slot is held until the job itself has settled.
              Effect.uninterruptible,
              encodeSlots.withPermits(1),
              // The deadline still ends the export's wait on time; the job then settles in the background.
              Effect.disconnect
            );

            totalBytes += processedBuffer.length;
            if (totalBytes > MAX_TOTAL_IMAGE_BYTES) return null;
            resolved[source] = `data:image/jpeg;base64,${processedBuffer.toString("base64")}`;
            return null;
          }).pipe(
            Effect.tapError((error) =>
              Effect.logWarning("PDF_EXPORT: Image processing failed", {
                requestId,
                assetId,
                error,
              })
            ),
            Effect.catchAll(() => Effect.succeed(null))
          );
        };

        yield* Effect.gen(function* () {
          // Resolve URLs first (inside the deadline: each lookup is a network call)
          const resolvedUrlMap = yield* tryAsync(
            async (signal) => {
              const urlMap = new Map<string, string>();
              for (const assetId of assetIds) {
                signal.throwIfAborted();
                // oxlint-disable-next-line no-await-in-loop
                const url = await pageService.resolveImageAssetUrl?.(workspaceSlug, assetId, projectId);
                if (url) urlMap.set(assetId, url);
              }
              return urlMap;
            },
            () => new Map<string, string>()
          ).pipe(recoverWithDefault(new Map<string, string>()));

          const downloads: Array<[string, ImageDownload]> = [
            ...Array.from(resolvedUrlMap, ([assetId, url]): [string, ImageDownload] => [
              assetId,
              (signal) => downloadAsset(url, signal),
            ]),
            ...externalUrls.map((url): [string, ImageDownload] => [url, () => fetchPublicImage(url)]),
            ...inlineImages.map((src): [string, ImageDownload] => [src, () => readInlineImage(src)]),
          ];

          if (downloads.length === 0) return;

          yield* Effect.forEach(downloads, processSingleImage, { concurrency: IMAGE_CONCURRENCY });
        }).pipe(
          Effect.timeout(Duration.millis(IMAGES_DEADLINE_MS)),
          Effect.catchAll(() => Effect.logWarning("PDF_EXPORT: Image processing deadline reached", { requestId }))
        );
        return { ...resolved };
      }),

    /**
     * Renders document to PDF buffer
     */
    renderPdf: (
      contentJSON: TipTapDocument,
      metadata: PDFExportMetadata,
      options: {
        title?: string;
        author?: string;
        subject?: string;
        pageSize?: "A4" | "A3" | "A2" | "LETTER" | "LEGAL" | "TABLOID";
        pageOrientation?: "portrait" | "landscape";
        noAssets?: boolean;
      },
      requestId: string
    ): Effect.Effect<Buffer, PdfGenerationError | PdfTimeoutError> =>
      Effect.gen(function* () {
        yield* Effect.logDebug("PDF_EXPORT: Rendering PDF", { requestId });

        const pdfBuffer = yield* tryAsync(
          () =>
            renderPlaneDocToPdfBuffer(contentJSON, {
              title: options.title,
              author: options.author,
              subject: options.subject,
              pageSize: options.pageSize,
              pageOrientation: options.pageOrientation,
              metadata,
              noAssets: options.noAssets,
            }),
          (cause) =>
            new PdfGenerationError({
              message: "Failed to render PDF",
              cause,
            })
        ).pipe(withTimeoutAndRetry("render PDF", { timeoutMs: PDF_RENDER_TIMEOUT_MS, maxRetries: 0 }));

        yield* Effect.logInfo("PDF_EXPORT: PDF rendered successfully", {
          requestId,
          size: pdfBuffer.length,
        });

        return pdfBuffer;
      }),
  }),
}) {}

/**
 * Main export pipeline - orchestrates the entire PDF export process
 * Separate function to avoid circular dependency in service definition
 */
export const exportToPdf = (
  input: PdfExportInput
): Effect.Effect<PdfExportResult, PdfContentFetchError | PdfGenerationError | PdfTimeoutError, PdfExportService> =>
  Effect.gen(function* () {
    const service = yield* PdfExportService;
    const { requestId, pageId, workspaceSlug, projectId, noAssets } = input;

    yield* Effect.logInfo("PDF_EXPORT: Starting export", { requestId, pageId, workspaceSlug });

    // Create page service
    const documentType = service.getDocumentType(input);
    const pageService = getPageService(documentType, {
      workspaceSlug,
      projectId: projectId || null,
      cookie: input.cookie,
      documentType,
      userId: "",
    });

    // Fetch content
    const content = yield* service.fetchPageContent(pageService, pageId, requestId);

    // Extract image sources
    const imageSources = service.extractImageSources(content.contentJSON as TipTapNode);

    // Fetch user mentions
    let metadata = yield* service.fetchUserMentions(pageService, pageId, requestId);

    // Process images if needed
    if (!noAssets && imageSources.length > 0) {
      const resolvedImages = yield* service.processImages(
        pageService,
        workspaceSlug,
        projectId,
        imageSources,
        requestId
      );
      metadata = { ...metadata, resolvedImageUrls: resolvedImages };
    }

    yield* Effect.logDebug("PDF_EXPORT: Metadata prepared", {
      requestId,
      userMentions: metadata.userMentions?.length ?? 0,
      resolvedImages: Object.keys(metadata.resolvedImageUrls ?? {}).length,
    });

    // Render PDF
    const documentTitle = input.title || content.titleHTML || undefined;
    const pdfBuffer = yield* service.renderPdf(
      content.contentJSON,
      metadata,
      {
        title: documentTitle,
        author: input.author,
        subject: input.subject,
        pageSize: input.pageSize,
        pageOrientation: input.pageOrientation,
        noAssets,
      },
      requestId
    );

    yield* Effect.logInfo("PDF_EXPORT: Export complete", {
      requestId,
      pageId,
      size: pdfBuffer.length,
    });

    return {
      pdfBuffer,
      outputFileName: input.fileName || `page-${pageId}.pdf`,
      pageId,
    };
  });
