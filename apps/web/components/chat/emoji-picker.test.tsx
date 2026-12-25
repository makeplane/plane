/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("next-themes", () => ({ useTheme: () => ({ resolvedTheme: "light" }) }));
vi.mock("emoji-picker-react", () => ({
  default: (props: { emojiStyle: string; onEmojiClick: (e: { emoji: string }) => void }) => (
    <button type="button" data-style={props.emojiStyle} onClick={() => props.onEmojiClick({ emoji: "😀" })}>
      an emoji
    </button>
  ),
  Categories: {},
  EmojiStyle: { NATIVE: "native" },
  Theme: { DARK: "dark", LIGHT: "light" },
}));

const { ChatEmojiPicker } = await import("./emoji-picker");
const onEmoji = vi.fn();
const onSticker = vi.fn();

// the emoji library is loaded on first use, which is slow on a busy machine
const LAZY = { timeout: 4000 };

describe("ChatEmojiPicker", () => {
  beforeEach(() => vi.clearAllMocks());

  it("hands over emojis one after another, drawn by the device and not by another site", async () => {
    render(<ChatEmojiPicker onEmoji={onEmoji} onSticker={onSticker} />);
    fireEvent.click(screen.getByRole("button", { name: "chat.emoji" }));

    const emoji = await screen.findByRole("button", { name: "an emoji" }, LAZY);
    expect(emoji.dataset.style).toBe("native");
    fireEvent.click(emoji);
    fireEvent.click(emoji);
    expect(onEmoji.mock.calls).toEqual([["😀"], ["😀"]]);
  });

  it("sends a sticker at once and closes", async () => {
    render(<ChatEmojiPicker onEmoji={onEmoji} onSticker={onSticker} />);
    fireEvent.click(screen.getByRole("button", { name: "chat.emoji" }));
    fireEvent.click(await screen.findByRole("button", { name: "chat.stickers" }));
    fireEvent.click(await screen.findByRole("button", { name: "🎉" }));

    expect(onSticker).toHaveBeenCalledExactlyOnceWith("🎉");
    expect(screen.queryByRole("button", { name: "🎉" })).toBeNull();
  });

  it("has no stickers where none can be sent", async () => {
    render(<ChatEmojiPicker onEmoji={onEmoji} />);
    fireEvent.click(screen.getByRole("button", { name: "chat.emoji" }));

    await screen.findByRole("button", { name: "an emoji" }, LAZY);
    expect(screen.queryByRole("button", { name: "chat.stickers" })).toBeNull();
  });
});
