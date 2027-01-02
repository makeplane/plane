/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Editor } from "@tiptap/core";
import { Plugin, PluginKey } from "@tiptap/pm/state";
// local imports
import { COL_DRAG_MARKER_CLASS, DROP_MARKER_CLASS, ROW_DRAG_MARKER_CLASS } from "../drag-handles/marker-utils";
import type { TableInfo } from "./utils";
import { createColumnInsertButton, createRowInsertButton, findAllTables } from "./utils";

const TABLE_INSERT_PLUGIN_KEY = new PluginKey("table-insert");

const isTableGuardedByView = (tableElement: HTMLElement): boolean =>
  tableElement.parentElement?.classList.contains("table-wrapper") ?? false;

export const TableInsertPlugin = (editor: Editor): Plugin => {
  const tableMap = new Map<HTMLElement, TableInfo>();

  const setupTable = (tableInfo: TableInfo) => {
    const { tableElement } = tableInfo;

    // Create and add column button if it doesn't exist
    if (!tableInfo.columnButtonElement) {
      const columnButton = createColumnInsertButton(editor, tableInfo);
      tableElement.appendChild(columnButton);
      tableInfo.columnButtonElement = columnButton;
    }

    // Create and add row button if it doesn't exist
    if (!tableInfo.rowButtonElement) {
      const rowButton = createRowInsertButton(editor, tableInfo);
      tableElement.appendChild(rowButton);
      tableInfo.rowButtonElement = rowButton;
    }

    // Create and add drag marker if it doesn't exist
    if (!tableInfo.dragMarkerContainerElement) {
      const dragMarker = createMarkerContainer();
      tableElement.appendChild(dragMarker);
      tableInfo.dragMarkerContainerElement = dragMarker;
    }

    tableMap.set(tableElement, tableInfo);
  };

  let isViewDestroyed = false;
  let initTimeoutId: ReturnType<typeof setTimeout> | null = null;

  const canSyncTableDOM = (): boolean =>
    !isViewDestroyed &&
    !editor.isDestroyed &&
    !editor.view?.isDestroyed &&
    (editor as Editor & { isEditorContentInitialized?: boolean }).isEditorContentInitialized !== false;

  const cleanupTable = (tableElement: HTMLElement) => {
    const tableInfo = tableMap.get(tableElement);
    // Avoid mutating a live table element inside view.dom if TableView is no longer wrapping it;
    // unguarded childList mutations on <table> trigger ProseMirror DOMObserver / Android Enter loops.
    const isLiveInView = editor.view?.dom?.contains(tableElement) ?? false;
    if (!isLiveInView || isTableGuardedByView(tableElement)) {
      tableInfo?.columnButtonElement?.remove();
      tableInfo?.rowButtonElement?.remove();
      tableInfo?.dragMarkerContainerElement?.remove();
    }
    tableMap.delete(tableElement);
  };

  const updateAllTables = () => {
    if (!canSyncTableDOM()) {
      return;
    }

    if (!editor.isEditable) {
      // Clean up all tables if editor is not editable
      tableMap.forEach((_, tableElement) => {
        cleanupTable(tableElement);
      });
      return;
    }

    const currentTables = findAllTables(editor);
    const currentTableElements = new Set(currentTables.map((t) => t.tableElement));

    // Remove buttons from tables that no longer exist
    tableMap.forEach((_, tableElement) => {
      if (!currentTableElements.has(tableElement)) {
        cleanupTable(tableElement);
      }
    });

    // Add buttons to new tables only when TableView is actively guarding mutations on <table>
    currentTables.forEach((tableInfo) => {
      if (!tableMap.has(tableInfo.tableElement) && isTableGuardedByView(tableInfo.tableElement)) {
        setupTable(tableInfo);
      }
    });
  };

  return new Plugin({
    key: TABLE_INSERT_PLUGIN_KEY,

    view() {
      isViewDestroyed = false;
      if (canSyncTableDOM()) {
        initTimeoutId = setTimeout(() => {
          initTimeoutId = null;
          updateAllTables();
        }, 0);
      }

      return {
        update(view, prevState) {
          // Update when document changes
          if (!prevState.doc.eq(view.state.doc)) {
            updateAllTables();
          }
        },
        destroy() {
          isViewDestroyed = true;
          if (initTimeoutId !== null) {
            clearTimeout(initTimeoutId);
            initTimeoutId = null;
          }
          // Clean up all tables
          tableMap.forEach((_, tableElement) => {
            cleanupTable(tableElement);
          });
          tableMap.clear();
        },
      };
    },
  });
};

const createMarkerContainer = (): HTMLElement => {
  const el = document.createElement("div");
  el.className = "table-drag-marker-container";
  el.contentEditable = "false";
  el.appendChild(createDropMarker());
  el.appendChild(createColDragMarker());
  el.appendChild(createRowDragMarker());
  return el;
};

const createDropMarker = (): HTMLElement => {
  const el = document.createElement("div");
  el.className = DROP_MARKER_CLASS;
  return el;
};

const createColDragMarker = (): HTMLElement => {
  const el = document.createElement("div");
  el.className = `${COL_DRAG_MARKER_CLASS} hidden`;

  return el;
};

const createRowDragMarker = (): HTMLElement => {
  const el = document.createElement("div");
  el.className = `${ROW_DRAG_MARKER_CLASS} hidden`;

  return el;
};
