/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Editor } from "@tiptap/core";
import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import type { Root } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { TEditorHookProps } from "@/types";
import { useEditor } from "../use-editor";

// The full extension set needs file, mention and collaboration handlers; the starter kit is enough here.
vi.mock("@/extensions", async () => {
  const { CustomStarterKitExtension } = await import("@/extensions/starter-kit");
  return { CoreEditorExtensions: () => [CustomStarterKitExtension({ enableHistory: false })] };
});

let editor: Editor | null = null;
let root: Root;

const Harness = ({ initialValue }: { initialValue: string }) => {
  editor = useEditor({ initialValue, fileHandler: { assetsUploadStatus: {} } } as unknown as TEditorHookProps);
  return null;
};

const renderEditor = async (initialValue: string) => {
  Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
  root = createRoot(document.createElement("div"));
  await act(() => root.render(createElement(Harness, { initialValue })));
  const container = document.createElement("div");
  container.innerHTML = editor?.getHTML() ?? "";
  return container;
};

afterEach(async () => {
  await act(() => root.unmount());
  editor = null;
  Reflect.deleteProperty(globalThis, "IS_REACT_ACT_ENVIRONMENT");
});

describe("useEditor", () => {
  it("lets each block take its direction from its own text", async () => {
    const html = await renderEditor(
      "<p>يراجع الشخص الآخر الـ payment webhook قبل الدمج.</p><p>English paragraph.</p><ul><li><p>item</p></li></ul>"
    );
    const blocks = [...html.querySelectorAll("p, ul, li")];
    expect(blocks).toHaveLength(5);
    for (const block of blocks) expect(block.getAttribute("dir")).toBe("auto");
  });

  it("indents lists on the inline-start side, so RTL lists indent from the right", async () => {
    const html = await renderEditor("<ul><li><p>a</p></li></ul><ol><li><p>b</p></li></ol>");
    for (const list of html.querySelectorAll("ul, ol")) {
      expect(list.classList.contains("ps-7")).toBe(true);
      expect(list.classList.contains("pl-7")).toBe(false);
    }
  });
});
