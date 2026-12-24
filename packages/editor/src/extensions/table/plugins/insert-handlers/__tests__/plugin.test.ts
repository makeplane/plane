/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Editor } from "@tiptap/core";
import { Plugin, PluginKey } from "@tiptap/pm/state";
import { EditorContent, useEditor } from "@tiptap/react";
import { StarterKit } from "@tiptap/starter-kit";
import { act, createElement, useEffect } from "react";
import { createRoot } from "react-dom/client";
import type { Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
// extensions
import { Table, TableCell, TableHeader, TableRow } from "@/extensions/table";

vi.hoisted(() => {
  Object.defineProperty(window.navigator, "userAgent", {
    value:
      "Mozilla/5.0 (Linux; Android 17; SM-S938B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/156.0.8078.47 Mobile Safari/537.36",
    configurable: true,
  });
});

function TransientPluginChild({ editor }: { editor: Editor }) {
  useEffect(() => {
    const key = new PluginKey("transientMenu");
    editor.registerPlugin(new Plugin({ key }));
    return () => {
      if (!editor.isDestroyed) {
        editor.unregisterPlugin(key);
      }
    };
  }, [editor]);

  return null;
}

describe("TableInsertPlugin", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
    container = document.createElement("div");
    document.body.append(container);
    root = createRoot(container);
  });

  afterEach(async () => {
    await act(async () => {
      root.unmount();
    });
    container.remove();
    Reflect.deleteProperty(globalThis, "IS_REACT_ACT_ENVIRONMENT");
  });

  it("adds insert controls while TableView is mounted and skips mutating unguarded tables on unmount", async () => {
    let mountedEditor: Editor | null = null;
    let docChangeCount = 0;

    function Harness() {
      const editor = useEditor({
        immediatelyRender: false,
        extensions: [
          StarterKit.configure({
            trailingNode: false,
            link: false,
            underline: false,
            listKeymap: false,
          }),
          Table,
          TableHeader,
          TableCell,
          TableRow,
        ],
        content: "<h1>Heading 1</h1><table><tbody><tr><td><p>Cell 1</p></td></tr></tbody></table><p></p>",
        onUpdate: () => {
          docChangeCount += 1;
        },
      });
      mountedEditor = editor;
      if (!editor) return null;
      return createElement(
        "div",
        null,
        createElement(EditorContent, { editor }),
        createElement(TransientPluginChild, { editor })
      );
    }

    await act(async () => {
      root.render(createElement(Harness));
    });

    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 25));
    });

    expect(mountedEditor).not.toBeNull();
    expect(container.querySelector(".table-wrapper table .table-column-insert-button")).not.toBeNull();
    expect(container.querySelector(".table-wrapper table .table-row-insert-button")).not.toBeNull();
    expect(container.querySelector(".table-wrapper table .table-drag-marker-container")).not.toBeNull();

    const viewDom = mountedEditor!.view.dom;
    docChangeCount = 0;

    await act(async () => {
      root.unmount();
    });

    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 25));
    });

    expect(docChangeCount).toBe(0);
    expect(mountedEditor!.isDestroyed).toBe(true);
    expect(viewDom.querySelector(".table-drag-marker-container")).toBeNull();
    expect(viewDom.querySelector(".table-column-insert-button")).toBeNull();
    expect(viewDom.querySelector(".table-row-insert-button")).toBeNull();
  });

  it("does not mutate an unguarded table element when TableView is not active", async () => {
    let mountedEditor: Editor | null = null;

    function Harness() {
      const editor = useEditor({
        immediatelyRender: false,
        extensions: [
          StarterKit.configure({
            trailingNode: false,
            link: false,
            underline: false,
            listKeymap: false,
          }),
          Table,
          TableHeader,
          TableCell,
          TableRow,
        ],
        content: "<h1>Heading 1</h1><table><tbody><tr><td><p>Cell 1</p></td></tr></tbody></table>",
      });
      mountedEditor = editor;
      if (!editor) return null;
      return createElement(EditorContent, { editor });
    }

    await act(async () => {
      root.render(createElement(Harness));
    });

    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 25));
    });

    // Replace NodeViews with empty map (leaving raw <table> without .table-wrapper) and trigger doc update
    mountedEditor!.view.setProps({ nodeViews: {} });
    mountedEditor!.commands.insertContentAt(1, "Updated ");

    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 25));
    });

    const rawTable = container.querySelector("table");
    expect(rawTable).not.toBeNull();
    expect(rawTable?.parentElement?.classList.contains("table-wrapper")).toBe(false);
    expect(rawTable?.querySelector(".table-drag-marker-container")).toBeNull();
    expect(rawTable?.querySelector(".table-column-insert-button")).toBeNull();
    expect(rawTable?.querySelector(".table-row-insert-button")).toBeNull();
  });
});
