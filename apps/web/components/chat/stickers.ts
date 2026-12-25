/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * The stickers: Microsoft's Fluent Emoji 3D art (MIT), served from public/stickers/fluent.
 *
 * A sticker is sent as a message that holds only its emoji, so notifications, search and any
 * other client still read it as text. A message with one emoji that has art is drawn as the sticker.
 */
export const STICKERS = [
  ..."😀😂🤣😊😍🥰😘😎🤩🥳🤗🤔🫡🤭🤫😏🙄😅😇🙃😉😋😜🤪😴🤤😢😭😤😡🤬🤯😱😳🥺🥹😬🫠🤒🤕🤧🤢🥶🥵🤠🤓🧐😈👻💀👽🤖🎃",
  ..."👍👎👏🙌🤝🙏💪👌🤞🤟👋🫶👀🧠",
  ..."💔💯🔥✨🌟💥🎉🎊🎁🎂🎈🏆🥇🎯🚀💡📌📈📉✅❌❓⏰💰💎🔒🔑🐞",
  ..."🐱🐶🐼🦊🦁🐸🐵🦄🐢🦉🌹🌻🍀🌈☕🍕🍔🍎🍉🍿",
  "❤️",
];

const codePoints = (emoji: string) => Array.from(emoji, (char) => char.codePointAt(0)?.toString(16)).join("-");

export const stickerUrl = (emoji: string) => `/stickers/fluent/${codePoints(emoji)}.webp`;

const withoutSelector = (emoji: string) => emoji.replaceAll("\uFE0F", "");

const known = new Map(STICKERS.map((emoji) => [withoutSelector(emoji), emoji]));

/** The art of an emoji, if there is any. */
export function stickerOf(emoji: string): string | undefined {
  const found = known.get(withoutSelector(emoji));
  return found && stickerUrl(found);
}

/** One emoji as a person sees it: a flag, or a picture with its skin tone and joined parts. */
const EMOJI =
  /\p{Regional_Indicator}{2}|\p{Extended_Pictographic}\uFE0F?\p{Emoji_Modifier}?(?:\u200D\p{Extended_Pictographic}\uFE0F?\p{Emoji_Modifier}?)*/gu;

const MAX_BIG_EMOJIS = 3;

/** The emojis of a message that holds nothing else and at most three of them, otherwise nothing. */
export function onlyEmojis(bodyHtml: string): string[] {
  const { body } = new DOMParser().parseFromString(bodyHtml, "text/html");
  if (body.querySelector(":not(p, span, br)")) return [];
  const text = (body.textContent ?? "").replace(/\s/g, "");
  const emojis = text.match(EMOJI) ?? [];
  return emojis.join("") === text && emojis.length <= MAX_BIG_EMOJIS ? emojis : [];
}
