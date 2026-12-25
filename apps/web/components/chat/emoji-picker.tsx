/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { lazy, Suspense, useState } from "react";
import { Popover, PopoverContent, PopoverTrigger } from "@makeplane/propel/components/popover";
import { ReactionOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
// local
import { STICKERS, stickerUrl } from "./stickers";

const EmojiPanel = lazy(() => import("./emoji-panel"));

type Props = {
  onEmoji: (emoji: string) => void;
  /** without it only emojis are offered */
  onSticker?: (emoji: string) => void;
};

/** The smiley button of the composer: emojis go into the text, a sticker is sent at once. */
export function ChatEmojiPicker({ onEmoji, onSticker }: Props) {
  const { t } = useTranslation();
  const [isOpen, setIsOpen] = useState(false);
  const [tab, setTab] = useState<"emoji" | "stickers">("emoji");
  const loading = <p className="p-4 text-center text-body-xs-regular text-tertiary">{t("chat.loading")}</p>;

  return (
    <Popover open={isOpen} onOpenChange={setIsOpen}>
      <PopoverTrigger
        render={
          <button
            type="button"
            aria-label={t("chat.emoji")}
            title={t("chat.emoji")}
            className="grid size-9 shrink-0 place-items-center rounded-full text-tertiary hover:bg-layer-1 hover:text-accent-primary"
          />
        }
      >
        <ReactionOutline className="size-5" />
      </PopoverTrigger>
      <PopoverContent variant="rich" side="top" align="end" sideOffset={8}>
        <div className="chat-view flex h-96 w-80 max-w-[calc(100vw-2rem)] flex-col">
          <div className="min-h-0 flex-1 overflow-hidden">
            {tab === "emoji" ? (
              <Suspense fallback={loading}>
                <EmojiPanel onEmoji={onEmoji} />
              </Suspense>
            ) : (
              <div className="grid h-full grid-cols-4 content-start gap-1 overflow-y-auto p-2">
                {STICKERS.map((emoji) => (
                  <button
                    key={emoji}
                    type="button"
                    aria-label={emoji}
                    onClick={() => {
                      setIsOpen(false);
                      onSticker?.(emoji);
                    }}
                    className="rounded-lg p-1.5 transition-transform hover:scale-110 hover:bg-layer-1"
                  >
                    <img src={stickerUrl(emoji)} alt="" loading="lazy" className="aspect-square w-full" />
                  </button>
                ))}
              </div>
            )}
          </div>
          {onSticker && (
            <div className="flex justify-center gap-1 border-t border-subtle p-1.5">
              {(["emoji", "stickers"] as const).map((key) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={tab === key}
                  onClick={() => setTab(key)}
                  className={cn("rounded-full px-3 py-1 text-body-xs-medium text-secondary hover:bg-layer-1", {
                    "bg-accent-subtle text-accent-primary": tab === key,
                  })}
                >
                  {t(key === "emoji" ? "chat.emojis" : "chat.stickers")}
                </button>
              ))}
            </div>
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}
