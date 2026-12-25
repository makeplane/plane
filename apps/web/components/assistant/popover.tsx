/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";

type TProps = { label: string; trigger: React.ReactNode; children: React.ReactNode };

/** A button of the composer and the card it opens above itself. */
export function ComposerPopover({ label, trigger, children }: TProps) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent | KeyboardEvent) => {
      if (event instanceof KeyboardEvent ? event.key === "Escape" : !root.current?.contains(event.target as Node))
        setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  return (
    <div ref={root}>
      <button
        type="button"
        className="flex items-center gap-1 rounded-md px-1.5 py-1 text-body-xs-medium text-secondary hover:bg-surface-2"
        aria-label={label}
        title={label}
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        {trigger}
      </button>
      {open && (
        <div
          role="dialog"
          aria-label={label}
          className="shadow-lg absolute inset-x-3 bottom-full z-10 mb-1 flex max-h-80 flex-col gap-2 overflow-y-auto rounded-lg border border-strong bg-surface-1 p-3 text-body-xs-regular text-secondary"
        >
          {children}
        </div>
      )}
    </div>
  );
}
