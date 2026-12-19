/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useLayoutEffect, useRef, useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Dialog, DialogContent } from "@makeplane/propel/components/dialog";
import { useTranslation } from "@plane/i18n";
// hooks
import { useSticky } from "@/hooks/use-stickies";
// components
import { STICKY_COLORS_LIST } from "../../editor/sticky-editor/color-palette";
// local imports
import { stickyPreviewText } from "./preview-text";
import { StickyNote } from "./root";

type Props = {
  stickyId: string;
  workspaceSlug: string;
};

/**
 * A sticky on the Home page: a small square with the start of its text. Text that does not fit
 * fades out at the bottom, and a click opens the whole sticky, bigger and editable, in a dialog.
 */
export const StickyTile = observer(function StickyTile(props: Props) {
  const { stickyId, workspaceSlug } = props;
  // states
  const [isOpen, setIsOpen] = useState(false);
  const [isOverflowing, setIsOverflowing] = useState(false);
  // refs
  const textRef = useRef<HTMLSpanElement>(null);
  // store hooks
  const { stickies } = useSticky();
  const { t } = useTranslation();
  // derived values
  const sticky = stickies[stickyId];
  const text = stickyPreviewText(sticky?.description_html);
  const backgroundColor =
    STICKY_COLORS_LIST.find((color) => color.key === sticky?.background_color)?.backgroundColor ??
    STICKY_COLORS_LIST[0].backgroundColor;

  useLayoutEffect(() => {
    const element = textRef.current;
    if (!element) return;
    const measure = () => setIsOverflowing(element.scrollHeight > element.clientHeight + 1);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const resizeObserver = new ResizeObserver(measure);
    resizeObserver.observe(element);
    return () => resizeObserver.disconnect();
  }, [text]);

  if (!sticky) return null;

  return (
    <>
      <button
        type="button"
        aria-label={text ? undefined : t("stickies.title")}
        data-overflowing={isOverflowing ? "true" : "false"}
        onClick={() => setIsOpen(true)}
        className="relative aspect-square w-full cursor-pointer overflow-hidden rounded-lg p-2.5 text-start"
        style={{ backgroundColor }}
      >
        <span
          ref={textRef}
          className="block h-full overflow-hidden text-body-xs-regular break-words whitespace-pre-wrap text-primary"
        >
          {text}
        </span>
        {isOverflowing && (
          <span
            aria-hidden
            className="pointer-events-none absolute inset-x-0 bottom-0 h-8"
            style={{ background: `linear-gradient(to top, ${backgroundColor}, transparent)` }}
          />
        )}
      </button>
      <Dialog open={isOpen} onOpenChange={setIsOpen}>
        <DialogContent size="sm" aria-label={t("stickies.title")}>
          <StickyNote workspaceSlug={workspaceSlug} stickyId={stickyId} onClose={() => setIsOpen(false)} showToolbar />
        </DialogContent>
      </Dialog>
    </>
  );
});
