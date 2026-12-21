/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Editor, getSchema } from "@tiptap/core";
import type { Content } from "@tiptap/core";
import { Collaboration } from "@tiptap/extension-collaboration";
import { StarterKit } from "@tiptap/starter-kit";
import { prosemirrorJSONToYDoc } from "@tiptap/y-tiptap";
import { afterEach, describe, expect, it } from "vitest";
import * as Y from "yjs";
import { Table, TableCell, TableHeader, TableRow } from "../table";

const extensions = [StarterKit.configure({ link: false, undoRedo: false }), Table, TableRow, TableHeader, TableCell];
const documentWithCell = (attrs: { colspan: number; rowspan: number }) => ({
  type: "doc",
  content: [
    {
      type: "table",
      content: [
        {
          type: "tableRow",
          content: [
            {
              type: "tableCell",
              attrs,
              content: [{ type: "paragraph", content: [{ type: "text", text: "a" }] }],
            },
          ],
        },
      ],
    },
  ],
});

let editor: Editor;

const createEditor = (options: { content?: Content; document?: Y.Doc }) => {
  editor = new Editor({
    element: document.createElement("div"),
    content: options.content,
    extensions: [...extensions, ...(options.document ? [Collaboration.configure({ document: options.document })] : [])],
  });
};
const cells = () => {
  const found: { colspan: unknown; rowspan: unknown; text: string }[] = [];
  editor.state.doc.descendants((node) => {
    if (node.type.name !== "tableCell" && node.type.name !== "tableHeader") return;
    found.push({ colspan: node.attrs.colspan, rowspan: node.attrs.rowspan, text: node.textContent });
  });
  return found;
};
const columnCount = () => editor.view.dom.querySelectorAll("col").length;

afterEach(async () => {
  // the table insert plugin reads the view in a timeout after it is created
  await new Promise((resolve) => setTimeout(resolve));
  editor.destroy();
});

describe("table cell spans", () => {
  it("limits the spans of cells parsed from HTML", () => {
    createEditor({
      content: `<table><tr><th colspan="5000"><p>a</p></th></tr><tr><td colspan="5000" rowspan="5000"><p>b</p></td></tr></table>`,
    });

    expect(cells()).toEqual([
      { colspan: 100, rowspan: 1, text: "a" },
      { colspan: 100, rowspan: 100, text: "b" },
    ]);
    expect(columnCount()).toBe(100);
  });

  it("limits the spans of cells loaded from JSON", () => {
    createEditor({ content: documentWithCell({ colspan: 5000, rowspan: 5000 }) });

    expect(cells()).toEqual([{ colspan: 100, rowspan: 100, text: "a" }]);
    expect(columnCount()).toBe(100);
  });

  it("limits the spans of cells synced from Yjs and leaves the shared document as it is", () => {
    const localDoc = new Y.Doc();
    createEditor({ document: localDoc });

    // the schema alone, as on the live server, stores the spans as they are
    const otherDoc = prosemirrorJSONToYDoc(
      getSchema(extensions),
      documentWithCell({ colspan: 5000, rowspan: 1 }),
      "default"
    );
    Y.applyUpdate(localDoc, Y.encodeStateAsUpdate(otherDoc), "provider");

    expect(cells()).toEqual([{ colspan: 100, rowspan: 1, text: "a" }]);
    expect(columnCount()).toBe(100);
    expect(localDoc.getXmlFragment("default").toString()).toBe(otherDoc.getXmlFragment("default").toString());
  });

  it.each([
    ["0", 1],
    ["-3", 1],
    ["abc", 1],
    ["2.7", 2],
    ["3", 3],
    ["100", 100],
  ])("reads a colspan of %s as %i", (colspan, expected) => {
    createEditor({ content: `<table><tr><td colspan="${colspan}"><p>a</p></td></tr></table>` });

    expect(cells()[0].colspan).toBe(expected);
    expect(columnCount()).toBe(expected);
  });
});
