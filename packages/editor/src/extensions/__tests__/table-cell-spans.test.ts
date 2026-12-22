/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Editor, getSchema } from "@tiptap/core";
import type { Content } from "@tiptap/core";
import { Collaboration } from "@tiptap/extension-collaboration";
import { TableMap } from "@tiptap/pm/tables";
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

const cell = (attrs = "") => `<td ${attrs}><p>a</p></td>`;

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

  // keep in sync with SPANS in apps/api/plane/tests/unit/utils/test_content_validator.py
  it.each([
    ["3", 3],
    ["100", 100],
    ["101", 100],
    ["5000", 100],
    ["9".repeat(5000), 100],
    [`${"0".repeat(5000)}7`, 7],
    ["0", 1],
    ["-3", 1],
    ["+5", 5],
    [" 5 ", 5],
    ["\u00a05", 1],
    ["\u001c5", 1],
    ["\u00855", 1],
    ["2.7", 2],
    [".5", 1],
    ["1_0", 1],
    ["1e2", 1],
    ["0x10", 1],
    ["5px", 5],
    ["", 1],
    ["abc", 1],
    ["Infinity", 1],
    ["\u0661\u0662", 1],
    ["\uff15", 1],
  ])("reads the span %j as %i", (span, expected) => {
    createEditor({ content: `<table><tr><td colspan="${span}"><p>a</p></td></tr></table>` });

    expect(cells()[0].colspan).toBe(expected);
    expect(columnCount()).toBe(expected);
  });
});

describe("table commands at the span limit", () => {
  type TCommand = "addColumnBefore" | "addColumnAfter" | "addRowBefore" | "addRowAfter" | "mergeCells" | "mergeOrSplit";

  // a cell that spans every column, above a row of single cells
  const wideCell = (span: number) =>
    `<table><tr>${cell(`colspan="${span}"`)}</tr><tr>${cell().repeat(span)}</tr></table>`;
  // a cell that spans every row, before a column of single cells
  const tallCell = (span: number) =>
    `<table><tr>${cell(`rowspan="${span}"`)}${cell()}</tr>${`<tr>${cell()}</tr>`.repeat(span - 1)}</table>`;

  const cellPosition = (index: number) => {
    const positions: number[] = [];
    editor.state.doc.descendants((node, pos) => {
      if (node.type.name === "tableCell") positions.push(pos);
    });
    return positions.at(index)!;
  };
  const selectCells = (anchor: number, head = anchor) =>
    editor.commands.setCellSelection({ anchorCell: cellPosition(anchor), headCell: cellPosition(head) });
  const tableSize = () => {
    const { width, height } = TableMap.get(editor.state.doc.firstChild!);
    return { width, height };
  };

  it.each<[string, string, TCommand, number]>([
    ["a column after the first one", wideCell(100), "addColumnAfter", 1],
    ["a column before the last one", wideCell(100), "addColumnBefore", -1],
    ["a row after the first one", tallCell(100), "addRowAfter", 1],
    ["a row before the last one", tallCell(100), "addRowBefore", -1],
  ])("does not add %s through a cell that spans 100", (_name, content, command, index) => {
    createEditor({ content });
    selectCells(index);
    const before = editor.getJSON();

    expect(editor.can()[command]()).toBe(false);
    expect(editor.commands[command]()).toBe(false);
    expect(editor.getJSON()).toEqual(before);
  });

  it.each<[string, string, TCommand, number, { width: number; height: number }]>([
    ["a column before it", wideCell(100), "addColumnBefore", 1, { width: 101, height: 2 }],
    ["a column after it", wideCell(100), "addColumnAfter", -1, { width: 101, height: 2 }],
    ["a row before it", tallCell(100), "addRowBefore", 1, { width: 2, height: 101 }],
    ["a row after it", tallCell(100), "addRowAfter", -1, { width: 2, height: 101 }],
  ])("adds %s when a cell spans 100", (_name, content, command, index, size) => {
    createEditor({ content });
    selectCells(index);

    expect(editor.commands[command]()).toBe(true);
    expect(tableSize()).toEqual(size);
  });

  it("adds a column before a cell that spans 100 columns and more than one row", () => {
    createEditor({ content: `<table><tr>${cell('colspan="100" rowspan="2"')}</tr><tr></tr></table>` });
    selectCells(0);

    expect(editor.commands.addColumnBefore()).toBe(true);
    expect(tableSize()).toEqual({ width: 101, height: 2 });
  });

  it.each<[string, TCommand, "colspan" | "rowspan"]>([
    [wideCell(99), "addColumnAfter", "colspan"],
    [tallCell(99), "addRowAfter", "rowspan"],
  ])("grows a cell up to a span of 100", (content, command, span) => {
    createEditor({ content });
    selectCells(1);

    expect(editor.commands[command]()).toBe(true);
    expect(cells()[0][span]).toBe(100);
  });

  it.each<[string, string]>([
    ["columns", `<table><tr>${cell().repeat(101)}</tr></table>`],
    ["rows", `<table>${`<tr>${cell()}</tr>`.repeat(101)}</table>`],
  ])("merges 100 %s but not 101", (_name, content) => {
    createEditor({ content });
    selectCells(0, -1);
    const before = editor.getJSON();

    expect(editor.can().mergeCells()).toBe(false);
    expect(editor.commands.mergeCells()).toBe(false);
    expect(editor.commands.mergeOrSplit()).toBe(false);
    expect(editor.getJSON()).toEqual(before);

    selectCells(0, -2);
    expect(editor.commands.mergeCells()).toBe(true);
    expect(cells()).toHaveLength(2);
  });
});
