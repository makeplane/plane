/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getAssetIdFromUrl, getFileMetaDataForUpload } from "./helper";

const PNG_SIGNATURE = new Uint8Array([
  0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 0x0d, 0x49, 0x48, 0x44, 0x52,
]);

describe("getFileMetaDataForUpload", () => {
  it.each([
    ["sample.txt", "plain text\n", "text/plain"],
    ["data.csv", "id,name\n1,Plane\n", "text/csv"],
    ["config.json", '{"key": "value"}', "application/json"],
    ["notes.md", "# Title\n\n- item", "text/markdown"],
    ["NOTES.MARKDOWN", "# Title", "text/markdown"],
    ["README", "Project readme\n", "text/plain"],
    ["empty.txt", "", "text/plain"],
    ["unicode.txt", "héllo wörld ✓", "text/plain"],
  ])("detects %s as %s from its extension when the content is text", async (name, content, expected) => {
    const file = new File([content], name, { type: "" });
    expect(await getFileMetaDataForUpload(file)).toEqual({ name, size: file.size, type: expected });
  });

  it("detects text that is not UTF-8, such as a Windows-1252 CSV", async () => {
    const file = new File([new Uint8Array([0x63, 0x61, 0x66, 0xe9, 0x2c, 0x31, 0x0d, 0x0a])], "export.csv", {
      type: "",
    });
    expect((await getFileMetaDataForUpload(file)).type).toBe("text/csv");
  });

  it("prefers the content signature over the extension", async () => {
    const file = new File([PNG_SIGNATURE], "image.txt", { type: "text/plain" });
    expect((await getFileMetaDataForUpload(file)).type).toBe("image/png");
  });

  it.each([
    ["binary.txt", new Uint8Array([0x48, 0x00, 0x49, 0x00])],
    ["control-bytes.csv", new Uint8Array([0x41, 0x01, 0x02, 0x41])],
  ])("does not trust a text extension on binary content (%s)", async (name, bytes) => {
    const file = new File([bytes], name, { type: "text/plain" });
    expect((await getFileMetaDataForUpload(file)).type).toBe("");
  });

  it.each(["page.html", "notes.constructor", "notes.__proto__"])(
    "does not map text content with an unlisted extension (%s)",
    async (name) => {
      const file = new File(["plain text"], name, { type: "text/plain" });
      expect((await getFileMetaDataForUpload(file)).type).toBe("");
    }
  );
});

describe("getAssetIdFromUrl", () => {
  it.each([
    ["https://cdn.plane.so/ws-id/abc-image.png", "abc-image.png"],
    ["https://cdn.plane.so/ws-id/image.png?id=5614&token=xyz", "image.png"],
    ["https://cdn.plane.so/ws-id/10315?size=medium", "10315"],
    ["https://cdn.plane.so/ws-id/thumb.png#frag", "thumb.png"],
    ["https://cdn.plane.so/ws-id/image.png/?id=5614", "image.png"],
    ["asset-uuid", "asset-uuid"],
  ])("extracts asset id from %j", (input, expected) => {
    expect(getAssetIdFromUrl(input)).toBe(expected);
  });

  // the key is placed in an API path, so it must always be a single, plain path segment
  it.each([
    ["https://cdn.plane.so/ws-id/..", ""],
    ["https://cdn.plane.so/ws-id/%2e%2e/", ""],
    ["https://cdn.plane.so/ws-id/a%2Fb", ""],
    ["https://cdn.plane.so/ws-id/a%5cb", ""],
    ["https://cdn.plane.so/ws-id/a\\b", "b"],
    ["https://cdn.plane.so/ws-id/a\tb.png", "ab.png"],
    ["custom://cdn.plane.so/ws-id/a\\b", ""],
    ["https://", ""],
  ])("keeps the key of %j to a single path segment", (input, expected) => {
    expect(getAssetIdFromUrl(input)).toBe(expected);
  });
});
