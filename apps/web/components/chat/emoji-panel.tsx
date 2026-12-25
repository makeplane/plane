/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTheme } from "next-themes";
import EmojiPicker, { Categories, EmojiStyle, Theme } from "emoji-picker-react";
import { useTranslation } from "@plane/i18n";

const CATEGORIES = [
  [Categories.SUGGESTED, "chat.emoji_recent"],
  [Categories.SMILEYS_PEOPLE, "chat.emoji_people"],
  [Categories.ANIMALS_NATURE, "chat.emoji_nature"],
  [Categories.FOOD_DRINK, "chat.emoji_food"],
  [Categories.TRAVEL_PLACES, "chat.emoji_travel"],
  [Categories.ACTIVITIES, "chat.emoji_activities"],
  [Categories.OBJECTS, "chat.emoji_objects"],
  [Categories.SYMBOLS, "chat.emoji_symbols"],
  [Categories.FLAGS, "chat.emoji_flags"],
] as const;

/** Its own module, so the library loads only when someone opens the picker. */
export default function EmojiPanel({ onEmoji }: { onEmoji: (emoji: string) => void }) {
  const { t } = useTranslation();
  const { resolvedTheme } = useTheme();
  return (
    <EmojiPicker
      // drawn by the device: the other styles load every picture from another site
      emojiStyle={EmojiStyle.NATIVE}
      theme={resolvedTheme?.includes("dark") ? Theme.DARK : Theme.LIGHT}
      categories={CATEGORIES.map(([category, label]) => ({ category, name: t(label) }))}
      searchPlaceholder={t("chat.emoji_search")}
      previewConfig={{ showPreview: false }}
      width="100%"
      height="100%"
      onEmojiClick={({ emoji }) => onEmoji(emoji)}
    />
  );
}
