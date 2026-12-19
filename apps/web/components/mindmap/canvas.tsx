/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { PointerEvent } from "react";
import { observer } from "mobx-react";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import { useModule } from "@/hooks/store/use-module";
import { NODE_HEIGHT, NODE_WIDTH, layoutTree, linkPath } from "./layout";
import { LinkEdge, LinkLabelEditor } from "./link-edge";
import { NodeCard } from "./node-card";
import { linkMidpoint } from "./progress";
import { useMindmap } from "./use-mindmap";
import { clampScale, wheelScale } from "./zoom";

type Props = { workspaceSlug: string; projectId: string; mindmapId: string };
type TView = { x: number; y: number; scale: number };
type TDrag = { sourceId: string; x: number; y: number };

const IDLE = () => {};

/** Pannable, zoomable mindmap: SVG edges under absolutely positioned node cards. */
export const MindmapCanvas = observer(function MindmapCanvas({ workspaceSlug, projectId, mindmapId }: Props) {
  const { t, currentLocale } = useTranslation();
  const moduleStore = useModule();
  const { mindmap, addNode, editNode, removeNode, addLink, editLink, removeLink, fillFromModules } = useMindmap(
    workspaceSlug,
    projectId,
    mindmapId
  );
  const [view, setView] = useState<TView>({ x: 40, y: 40, scale: 1 });
  const [selectedLinkId, setSelectedLinkId] = useState<string | null>(null);
  const [drag, setDrag] = useState<TDrag | null>(null);
  const [focusNodeId, setFocusNodeId] = useState<string | null>(null);
  const clearFocus = useCallback(() => setFocusNodeId(null), []);
  const frameRef = useRef<HTMLDivElement | null>(null);
  const viewRef = useRef(view);
  viewRef.current = view;

  useEffect(() => {
    moduleStore.fetchModules(workspaceSlug, projectId).catch(IDLE);
    moduleStore.fetchHierarchyProgress(workspaceSlug, projectId).catch(IDLE);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the store object is stable; refetch only per project
  }, [workspaceSlug, projectId]);

  const positions = useMemo(
    () => layoutTree(mindmap?.nodes ?? [], currentLocale === "fa" ? "rtl" : "ltr"),
    [mindmap?.nodes, currentLocale]
  );

  // ctrl + wheel zoom. A callback ref attaches the (non-passive) listener whenever the frame mounts,
  // which is after the data has loaded, and detaches it when it unmounts.
  const frameCleanupRef = useRef<(() => void) | null>(null);
  const setFrame = useCallback((frame: HTMLDivElement | null) => {
    frameCleanupRef.current?.();
    frameCleanupRef.current = null;
    frameRef.current = frame;
    if (!frame) return;
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey) return;
      e.preventDefault();
      setView((v) => ({ ...v, scale: wheelScale(v.scale, e.deltaY) }));
    };
    frame.addEventListener("wheel", onWheel, { passive: false });
    frameCleanupRef.current = () => frame.removeEventListener("wheel", onWheel);
  }, []);

  const toWorld = (clientX: number, clientY: number) => {
    const rect = frameRef.current?.getBoundingClientRect();
    const v = viewRef.current;
    return { x: (clientX - (rect?.left ?? 0) - v.x) / v.scale, y: (clientY - (rect?.top ?? 0) - v.y) / v.scale };
  };

  const handleBackgroundPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    setSelectedLinkId(null);
    const start = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y };
    const move = (ev: globalThis.PointerEvent) =>
      setView((v) => ({ ...v, x: start.vx + ev.clientX - start.x, y: start.vy + ev.clientY - start.y }));
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const handleConnectStart = (sourceId: string, e: PointerEvent<HTMLElement>) => {
    const startPoint = toWorld(e.clientX, e.clientY);
    setDrag({ sourceId, ...startPoint });
    const move = (ev: globalThis.PointerEvent) => setDrag({ sourceId, ...toWorld(ev.clientX, ev.clientY) });
    const up = (ev: globalThis.PointerEvent) => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      setDrag(null);
      const targetId = document.elementFromPoint(ev.clientX, ev.clientY)?.closest<HTMLElement>("[data-node-id]")
        ?.dataset.nodeId;
      if (targetId && targetId !== sourceId) {
        addLink(sourceId, targetId)
          .then((link) => setSelectedLinkId(link.id))
          .catch(IDLE);
      }
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const handleFill = () => {
    fillFromModules()
      .then((count) => setToast({ type: "success", title: t("mindmap.filled", { count }) }))
      .catch(IDLE);
  };

  /** Creates a node under `parentId` (null = root) and asks it to take focus once rendered. */
  const createNode = (parentId: string | null) => {
    addNode(parentId, "")
      .then((node) => setFocusNodeId(node.id))
      .catch(IDLE);
  };

  if (!mindmap) return null;
  const selectedLink = mindmap.links.find((l) => l.id === selectedLinkId);
  const zoom = (factor: number) => setView((v) => ({ ...v, scale: clampScale(v.scale * factor) }));
  const rootId = mindmap.nodes.find((n) => n.parent_id === null)?.id;
  const dragFrom = drag ? positions[drag.sourceId] : undefined;

  return (
    <div className="relative size-full overflow-hidden bg-surface-2" dir="ltr">
      <div className="absolute end-3 top-3 z-30 flex items-center gap-1 rounded-md border border-subtle bg-surface-1 p-1 text-12">
        <button type="button" onClick={handleFill} className="px-2 py-1 text-secondary">
          {t("mindmap.fill_from_modules")}
        </button>
        <button
          type="button"
          aria-label={t("mindmap.zoom_out")}
          onClick={() => zoom(1 / 1.2)}
          className="px-2 py-1 text-secondary"
        >
          -
        </button>
        <button
          type="button"
          aria-label={t("mindmap.zoom_reset")}
          onClick={() => setView({ x: 40, y: 40, scale: 1 })}
          className="px-2 py-1 text-secondary"
        >
          {Math.round(view.scale * 100)}%
        </button>
        <button
          type="button"
          aria-label={t("mindmap.zoom_in")}
          onClick={() => zoom(1.2)}
          className="px-2 py-1 text-secondary"
        >
          +
        </button>
      </div>
      <div ref={setFrame} className="size-full cursor-grab" onPointerDown={handleBackgroundPointerDown}>
        {mindmap.nodes.length === 0 && (
          <div className="flex flex-col items-start gap-3 p-6">
            <p className="text-13 text-tertiary">{t("mindmap.empty_nodes")}</p>
            <button
              type="button"
              onPointerDown={(e) => e.stopPropagation()}
              onClick={() => createNode(null)}
              className="rounded-md bg-accent-primary px-3 py-1.5 text-13 font-medium text-on-color hover:opacity-90"
            >
              {t("mindmap.add_root")}
            </button>
          </div>
        )}
        <div
          className="relative"
          style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})`, transformOrigin: "0 0" }}
        >
          <svg className="pointer-events-none absolute top-0 left-0 overflow-visible" width={1} height={1}>
            {mindmap.nodes.map((n) => {
              const from = n.parent_id ? positions[n.parent_id] : undefined;
              const to = positions[n.id];
              return from && to ? (
                <path
                  key={n.id}
                  d={linkPath(from, to)}
                  fill="none"
                  stroke="currentColor"
                  className="text-tertiary"
                  strokeWidth={1.5}
                />
              ) : null;
            })}
            <g className="pointer-events-auto">
              {mindmap.links.map((l) => {
                const from = positions[l.source_id];
                const to = positions[l.target_id];
                return from && to ? (
                  <LinkEdge
                    key={l.id}
                    link={l}
                    from={from}
                    to={to}
                    selected={l.id === selectedLinkId}
                    onSelect={setSelectedLinkId}
                  />
                ) : null;
              })}
            </g>
            {drag && dragFrom && (
              <line
                x1={dragFrom.x + NODE_WIDTH / 2}
                y1={dragFrom.y + NODE_HEIGHT / 2}
                x2={drag.x}
                y2={drag.y}
                stroke="currentColor"
                className="text-accent-primary"
                strokeDasharray="4 4"
              />
            )}
          </svg>
          {mindmap.nodes.map((n) =>
            positions[n.id] ? (
              <NodeCard
                key={n.id}
                node={n}
                position={positions[n.id]}
                workspaceSlug={workspaceSlug}
                projectId={projectId}
                isRoot={n.id === rootId}
                onEdit={editNode}
                shouldFocus={n.id === focusNodeId}
                onFocused={clearFocus}
                onAddChild={createNode}
                onAddSibling={() => createNode(n.parent_id)}
                onDelete={(id) => removeNode(id).catch(IDLE)}
                onConnectStart={handleConnectStart}
              />
            ) : null
          )}
          {selectedLink && positions[selectedLink.source_id] && positions[selectedLink.target_id] && (
            <LinkLabelEditor
              link={selectedLink}
              at={linkMidpoint(positions[selectedLink.source_id], positions[selectedLink.target_id])}
              onCommit={(label) => editLink(selectedLink.id, label).catch(IDLE)}
              onDelete={() => {
                setSelectedLinkId(null);
                removeLink(selectedLink.id).catch(IDLE);
              }}
            />
          )}
        </div>
      </div>
    </div>
  );
});
