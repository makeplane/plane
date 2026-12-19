/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import type { ChangeEvent, KeyboardEvent, PointerEvent } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { MODULE_STATUS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { TMindmapNode } from "@plane/types";
import { useModule } from "@/hooks/store/use-module";
import { NODE_HEIGHT, NODE_WIDTH } from "./layout";
import { ModulePicker } from "./module-picker";
import { applyModulePick, filterModules, findModuleTrigger } from "./module-trigger";
import { progressPercent } from "./progress";

const AFFORDANCE =
  "absolute z-10 flex size-5 items-center justify-center rounded-full border border-subtle bg-surface-1 text-14 leading-none text-secondary hover:text-accent-primary focus-visible:text-accent-primary";

type TTrigger = { start: number; query: string };

type Props = {
  node: TMindmapNode;
  position: { x: number; y: number };
  workspaceSlug: string;
  projectId: string;
  isRoot: boolean;
  onEdit: (nodeId: string, data: { text?: string; module_id?: string | null }) => Promise<void>;
  onAddChild: (nodeId: string) => void;
  onAddSibling: (nodeId: string) => void;
  onDelete: (nodeId: string) => void;
  onConnectStart: (nodeId: string, event: PointerEvent<HTMLElement>) => void;
  /** When true the text input takes focus (a node that was just created). */
  shouldFocus?: boolean;
  /** Called once the input has been focused so the parent can clear its request. */
  onFocused?: () => void;
};

/** One mindmap node: editable text, optional live module info, a menu and a connector handle. */
export const NodeCard = observer(function NodeCard(props: Props) {
  const { node, position, workspaceSlug, projectId, isRoot, onEdit, onAddChild, onAddSibling, onDelete } = props;
  const { t, currentLocale } = useTranslation();
  const moduleStore = useModule();
  const [draft, setDraft] = useState(node.text);
  const [trigger, setTrigger] = useState<TTrigger | null>(null);
  const [caret, setCaret] = useState(0);
  const [activeIndex, setActiveIndex] = useState(0);
  const [menuOpen, setMenuOpen] = useState(false);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => setDraft(node.text), [node.text]);

  const { shouldFocus, onFocused } = props;
  const onFocusedRef = useRef(onFocused);
  onFocusedRef.current = onFocused;
  useEffect(() => {
    if (!shouldFocus) return;
    inputRef.current?.focus();
    onFocusedRef.current?.();
  }, [shouldFocus]);

  const matches = trigger
    ? filterModules(
        (moduleStore.getProjectModuleDetails(projectId) ?? []).map((m) => ({ id: m.id, name: m.name })),
        trigger.query
      )
    : [];

  const boundModule = node.module_id ? moduleStore.getModuleById(node.module_id) : null;
  const statusMeta = boundModule?.status ? MODULE_STATUS.find((s) => s.value === boundModule.status) : undefined;
  const percent = progressPercent(node.module_id ? moduleStore.progressMap[node.module_id] : undefined);

  const commitText = () => {
    if (draft !== node.text) onEdit(node.id, { text: draft }).catch(() => {});
  };

  const handleChange = (e: ChangeEvent<HTMLInputElement>) => {
    const caretPos = e.target.selectionStart ?? e.target.value.length;
    setDraft(e.target.value);
    setCaret(caretPos);
    setTrigger(findModuleTrigger(e.target.value, caretPos));
    setActiveIndex(0);
  };

  const pick = (moduleId: string) => {
    if (!trigger) return;
    const text = applyModulePick(draft, trigger, caret);
    setTrigger(null);
    setDraft(text);
    onEdit(node.id, { text, module_id: moduleId }).catch(() => {});
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (trigger && matches.length > 0) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const step = e.key === "ArrowDown" ? 1 : -1;
        setActiveIndex((i) => (i + step + matches.length) % matches.length);
        return;
      }
      if (e.key === "Enter") {
        e.preventDefault();
        pick(matches[Math.min(activeIndex, matches.length - 1)].id);
        return;
      }
    }
    if (e.key === "Escape") {
      if (trigger) setTrigger(null);
      else e.currentTarget.blur();
      return;
    }
    if (e.key === "Enter") e.currentTarget.blur();
  };

  const menuItems: { key: string; label: string; run: () => void; show: boolean }[] = [
    { key: "child", label: t("mindmap.add_child"), run: () => onAddChild(node.id), show: true },
    { key: "sibling", label: t("mindmap.add_sibling"), run: () => onAddSibling(node.id), show: !isRoot },
    {
      key: "unbind",
      label: t("mindmap.unbind"),
      run: () => onEdit(node.id, { module_id: null }).catch(() => {}),
      show: Boolean(node.module_id) || node.module_unavailable,
    },
    { key: "delete", label: t("mindmap.delete"), run: () => onDelete(node.id), show: true },
  ];

  return (
    <div
      data-node-id={node.id}
      className="absolute rounded-lg border border-subtle bg-surface-1 px-2 py-1 shadow-raised-100"
      style={{ left: position.x, top: position.y, width: NODE_WIDTH, height: NODE_HEIGHT }}
      onPointerDown={(e) => e.stopPropagation()}
    >
      <input
        ref={inputRef}
        value={draft}
        onChange={handleChange}
        onKeyDown={handleKeyDown}
        onBlur={() => {
          setTrigger(null);
          commitText();
        }}
        className="w-full bg-transparent text-13 font-medium text-primary outline-none select-text"
      />
      {node.module_unavailable ? (
        <p className="truncate text-11 text-tertiary">{t("mindmap.module_unavailable")}</p>
      ) : (
        node.module_id && (
          <div className="mt-1">
            <Link
              href={`/${workspaceSlug}/projects/${projectId}/modules/${node.module_id}`}
              className="block truncate text-11 text-accent-primary"
            >
              {boundModule?.name}
            </Link>
            <div className="mt-0.5 flex items-center gap-1">
              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-layer-1">
                <div className="h-full bg-accent-primary" style={{ width: `${percent}%` }} />
              </div>
              <span className="text-10 text-tertiary">{percent}%</span>
              {statusMeta && (
                <span className="text-10" style={{ color: statusMeta.color }}>
                  {t(statusMeta.i18n_label)}
                </span>
              )}
            </div>
          </div>
        )
      )}
      {trigger && <ModulePicker modules={matches} activeIndex={activeIndex} onPick={pick} />}
      {/* The canvas is always dir="ltr"; children grow to the left in rtl locales, so the child button follows them. */}
      <button
        type="button"
        aria-label={t("mindmap.add_child")}
        title={t("mindmap.add_child")}
        onClick={() => onAddChild(node.id)}
        className={`${AFFORDANCE} top-1/2 -translate-y-1/2 ${currentLocale === "fa" ? "-left-2.5" : "-right-2.5"}`}
      >
        +
      </button>
      {!isRoot && (
        <button
          type="button"
          aria-label={t("mindmap.add_sibling")}
          title={t("mindmap.add_sibling")}
          onClick={() => onAddSibling(node.id)}
          className={`${AFFORDANCE} -bottom-2.5 left-1/2 -translate-x-1/2`}
        >
          ↓
        </button>
      )}
      <button
        type="button"
        aria-label={t("mindmap.title")}
        onClick={() => setMenuOpen((o) => !o)}
        className="absolute end-1 top-1 px-1 text-12 text-tertiary"
      >
        ⋯
      </button>
      {menuOpen && (
        <div className="absolute end-1 top-6 z-20 min-w-32 rounded-md border border-subtle bg-surface-1 p-1 shadow-raised-200">
          {menuItems
            .filter((item) => item.show)
            .map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() => {
                  setMenuOpen(false);
                  item.run();
                }}
                className="block w-full rounded-sm px-2 py-1 text-start text-12 text-secondary hover:bg-layer-1-hover"
              >
                {item.label}
              </button>
            ))}
        </div>
      )}
      <div
        role="presentation"
        onPointerDown={(e) => {
          e.stopPropagation();
          props.onConnectStart(node.id, e);
        }}
        className="absolute start-1/2 -top-2 z-10 size-4 -translate-x-1/2 cursor-crosshair rounded-full border-2 border-accent-strong bg-surface-1 hover:bg-accent-primary"
      />
    </div>
  );
});
