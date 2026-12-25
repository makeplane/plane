/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { existsSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { onlyEmojis, stickerOf, STICKERS, stickerUrl } from "./stickers";

describe("stickers", () => {
  it("has the art of every sticker it offers", () => {
    const missing = STICKERS.filter((emoji) => !existsSync(join(process.cwd(), "public", stickerUrl(emoji))));
    expect(missing).toEqual([]);
  });

  it("finds the art with or without the emoji selector", () => {
    expect(stickerOf("❤")).toBe(stickerOf("❤️"));
    expect(stickerOf("❤")).toBeDefined();
    expect(stickerOf("🇮🇷")).toBeUndefined();
  });
});

describe("onlyEmojis", () => {
  it.each([
    ["<p>🎉</p>", ["🎉"]],
    ['<p><span data-type="emoji" data-name="tada">🎉</span> 👍🏽</p>', ["🎉", "👍🏽"]],
    ["<p>👨‍👩‍👧</p>", ["👨‍👩‍👧"]],
    ["<p>🇮🇷</p>", ["🇮🇷"]],
  ])("reads %s as emojis", (html, emojis) => expect(onlyEmojis(html)).toEqual(emojis));

  it.each(["<p>سلام 🎉</p>", "<p>12</p>", "<p>🎉🎉🎉🎉</p>", '<p><a href="/x">🎉</a></p>', "<p></p>", ""])(
    "leaves %s as text",
    (html) => expect(onlyEmojis(html)).toEqual([])
  );
});
