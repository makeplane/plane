/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Editor } from "@tiptap/core";
import { Collaboration } from "@tiptap/extension-collaboration";
import { EditorContent } from "@tiptap/react";
import { yUndoPluginKey } from "@tiptap/y-tiptap";
import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import type { Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as Y from "yjs";
import type { TEditorHookProps, TFileHandler } from "@/types";
import { useEditor } from "../use-editor";

// its CommonJS build loads a second copy of prosemirror-state in the test runner
vi.mock("prosemirror-codemark", () => ({ default: () => [] }));

// an http source, because the restore plugin leaves asset IDs to the image view
const SRC = "https://example.com/a.png";
const IMAGE = { type: "imageComponent", attrs: { src: SRC, id: "image-1", status: "uploaded" } };
const IMAGE_HTML = `<image-component src="${SRC}" id="image-1" status="uploaded"></image-component>`;

const fileHandler = {
  assetsUploadStatus: {},
  cancel: vi.fn(),
  checkIfAssetExists: vi.fn(async () => true),
  delete: vi.fn(async () => {}),
  duplicate: vi.fn(async () => ""),
  getAssetDownloadSrc: vi.fn(async (path: string) => path),
  getAssetSrc: vi.fn(async (path: string) => path),
  restore: vi.fn(async () => {}),
  upload: vi.fn(async () => ""),
  validation: { maxFileSize: 1 },
} satisfies TFileHandler;

let root: Root;
let editor: Editor;

function Harness(props: Partial<TEditorHookProps>) {
  const current = useEditor({
    disabledExtensions: [],
    editable: true,
    enableHistory: false,
    fileHandler,
    flaggedExtensions: [],
    getEditorMetaData: () => ({ file_assets: [], user_mentions: [] }),
    id: "editor",
    mentionHandler: { renderComponent: () => null },
    ...props,
  } as TEditorHookProps);
  if (current) editor = current;
  return createElement(EditorContent, { editor: current });
}
const render = (props: Partial<TEditorHookProps>) => act(async () => root.render(createElement(Harness, props)));

const imageCount = () => {
  let count = 0;
  editor.state.doc.descendants((node) => {
    if (node.type.name === IMAGE.type) count += 1;
  });
  return count;
};
const deleteImage = () =>
  editor.state.doc.descendants((node, pos) => {
    if (node.type.name === IMAGE.type) editor.commands.deleteRange({ from: pos, to: pos + node.nodeSize });
  });

beforeEach(() => {
  Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
  vi.clearAllMocks();
  root = createRoot(document.createElement("div"));
});

afterEach(async () => {
  await act(async () => root.unmount());
  Reflect.deleteProperty(globalThis, "IS_REACT_ACT_ENVIRONMENT");
});

describe("file tracking in a collaborative editor", () => {
  let localDoc: Y.Doc;
  let otherDoc: Y.Doc;
  const assets = () => editor.storage.utility.assetsList.map((asset) => asset.src);

  // applies a change made in another client's copy of the document
  const changeFromOtherClient = (change: (fragment: Y.XmlFragment) => void) =>
    act(async () => {
      Y.applyUpdate(otherDoc, Y.encodeStateAsUpdate(localDoc));
      change(otherDoc.getXmlFragment("default"));
      Y.applyUpdate(localDoc, Y.encodeStateAsUpdate(otherDoc), "provider");
    });
  const addImageFromOtherClient = () =>
    changeFromOtherClient((fragment) => {
      const image = new Y.XmlElement(IMAGE.type);
      Object.entries(IMAGE.attrs).forEach(([name, value]) => image.setAttribute(name, value));
      fragment.insert(0, [image]);
    });
  const removeImageFromOtherClient = () => changeFromOtherClient((fragment) => fragment.delete(0, 1));
  const undoManager = () => yUndoPluginKey.getState(editor.state).undoManager as Y.UndoManager;

  beforeEach(async () => {
    localDoc = new Y.Doc();
    otherDoc = new Y.Doc();
    await render({ extensions: [Collaboration.configure({ document: localDoc })] });
  });

  it("does not delete a file when another client removes it, and takes it off the assets list", async () => {
    await addImageFromOtherClient();
    expect(imageCount()).toBe(1);
    expect(assets()).toEqual([SRC]);

    await removeImageFromOtherClient();
    expect(imageCount()).toBe(0);
    expect(assets()).toEqual([]);
    expect(fileHandler.delete).not.toHaveBeenCalled();
  });

  it("deletes a file the user removes, whoever added it", async () => {
    await addImageFromOtherClient();
    await act(async () => deleteImage());

    expect(imageCount()).toBe(0);
    expect(fileHandler.delete).toHaveBeenCalledExactlyOnceWith(SRC);
  });

  it("restores and deletes the file when the user undoes and redoes removing it", async () => {
    await act(async () => void editor.commands.insertContentAt(0, IMAGE));
    undoManager().stopCapturing();
    await act(async () => deleteImage());
    expect(fileHandler.delete).toHaveBeenCalledTimes(1);

    await act(async () => void editor.commands.undo());
    expect(imageCount()).toBe(1);
    expect(assets()).toEqual([SRC]);
    expect(fileHandler.restore).toHaveBeenCalledExactlyOnceWith(SRC);

    await act(async () => void editor.commands.redo());
    expect(imageCount()).toBe(0);
    expect(fileHandler.delete).toHaveBeenCalledTimes(2);
  });

  it("does not restore a file when another client adds it back", async () => {
    await addImageFromOtherClient();
    await act(async () => deleteImage());
    await addImageFromOtherClient();

    expect(imageCount()).toBe(1);
    expect(assets()).toEqual([SRC]);
    expect(fileHandler.restore).not.toHaveBeenCalled();
  });

  it("restores a file the user adds back after another client removed it", async () => {
    await addImageFromOtherClient();
    await removeImageFromOtherClient();
    await act(async () => void editor.commands.insertContentAt(0, IMAGE));

    expect(fileHandler.restore).toHaveBeenCalledExactlyOnceWith(SRC);
  });
});

describe("file tracking when the saved content is synced into the editor", () => {
  it("does not delete a file that the new content no longer has", async () => {
    await render({ initialValue: `${IMAGE_HTML}<p>text</p>`, value: `${IMAGE_HTML}<p>text</p>` });
    expect(imageCount()).toBe(1);

    await render({ initialValue: `${IMAGE_HTML}<p>text</p>`, value: "<p>text</p>" });
    expect(imageCount()).toBe(0);
    expect(fileHandler.delete).not.toHaveBeenCalled();
  });
});
