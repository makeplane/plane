/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import { useTranslation } from "@plane/i18n";
import type { TMindmapLink } from "@plane/types";
import { linkArcPath } from "./layout";
import { linkMidpoint } from "./progress";

type TPoint = { x: number; y: number };

type Props = {
  link: TMindmapLink;
  from: TPoint;
  to: TPoint;
  selected: boolean;
  onSelect: (linkId: string) => void;
};

const LABEL_CHAR_WIDTH = 7;

/** One dashed link: the curve (wide invisible stroke for easy clicking) and its label on a background rect. */
export function LinkEdge({ link, from, to, selected, onSelect }: Props) {
  const mid = linkMidpoint(from, to);
  const width = Math.max(link.label.length * LABEL_CHAR_WIDTH + 16, 24);
  return (
    <g onClick={() => onSelect(link.id)} className="cursor-pointer">
      <path d={linkArcPath(from, to)} fill="none" stroke="transparent" strokeWidth={14} />
      <path
        d={linkArcPath(from, to)}
        fill="none"
        stroke="currentColor"
        className={selected ? "text-accent-primary" : "text-secondary"}
        strokeWidth={selected ? 2.5 : 1.5}
        strokeDasharray="6 4"
      />
      {link.label ? (
        <>
          <rect
            x={mid.x - width / 2}
            y={mid.y - 10}
            width={width}
            height={20}
            rx={4}
            fill="var(--background-color-surface-1)"
            stroke="var(--border-color-strong)"
          />
          <text
            x={mid.x}
            y={mid.y + 4}
            textAnchor="middle"
            fontSize={11}
            fill="currentColor"
            className="text-secondary"
          >
            {link.label}
          </text>
        </>
      ) : (
        <>
          <circle
            cx={mid.x}
            cy={mid.y}
            r={8}
            fill="var(--background-color-surface-1)"
            stroke="currentColor"
            className="text-accent-primary"
          />
          <text
            x={mid.x}
            y={mid.y + 4}
            textAnchor="middle"
            fontSize={12}
            fill="currentColor"
            className="text-accent-primary"
          >
            +
          </text>
        </>
      )}
    </g>
  );
}

type EditorProps = {
  link: TMindmapLink;
  at: TPoint;
  onCommit: (label: string) => void;
  onDelete: () => void;
};

/** Inline label input plus delete button, shown over the selected link's midpoint. */
export function LinkLabelEditor({ link, at, onCommit, onDelete }: EditorProps) {
  const { t } = useTranslation();
  const [value, setValue] = useState(link.label);
  const inputRef = useRef<HTMLInputElement>(null);
  useEffect(() => inputRef.current?.focus(), [link.id]);
  useEffect(() => setValue(link.label), [link.id, link.label]);
  return (
    <div
      className="absolute z-10 flex -translate-x-1/2 -translate-y-1/2 items-center gap-1 rounded-md border border-subtle bg-surface-1 p-1 shadow-raised-100"
      style={{ left: at.x, top: at.y }}
      onPointerDown={(e) => e.stopPropagation()}
    >
      <input
        ref={inputRef}
        value={value}
        placeholder={t("mindmap.link_label_placeholder")}
        onChange={(e) => setValue(e.target.value)}
        onBlur={() => value !== link.label && onCommit(value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") e.currentTarget.blur();
        }}
        className="w-32 bg-transparent px-1 text-12 outline-none select-text"
      />
      <button
        type="button"
        aria-label={t("mindmap.delete")}
        onMouseDown={(e) => e.preventDefault()}
        onClick={onDelete}
        className="px-1 text-12 text-danger-primary"
      >
        ×
      </button>
    </div>
  );
}
