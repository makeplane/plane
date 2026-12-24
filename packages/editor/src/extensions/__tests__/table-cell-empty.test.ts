/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Editor } from "@tiptap/core";
import { Schema } from "@tiptap/pm/model";
import { CellSelection, TableMap } from "@tiptap/pm/tables";
import { describe, expect, it } from "vitest";
import { CORE_EXTENSIONS } from "@/constants/extension";
import { CustomImageExtensionConfig } from "@/extensions/custom-image/extension-config";
import { CustomStarterKitExtension } from "@/extensions/starter-kit";
import { Table, TableCell, TableHeader, TableRow } from "@/extensions/table";
import { handleDeleteKeyOnTable } from "@/extensions/table/table/utilities/delete-key-shortcut";
import { isCellEmpty } from "@/extensions/table/table/utilities/helpers";

const schema = new Schema({
  nodes: {
    doc: { content: "tableCell+" },
    tableCell: { content: "block+" },
    [CORE_EXTENSIONS.PARAGRAPH]: { group: "block", content: "inline*" },
    [CORE_EXTENSIONS.CUSTOM_IMAGE]: { group: "block", atom: true, attrs: { src: { default: null } } },
    [CORE_EXTENSIONS.HORIZONTAL_RULE]: { group: "block" },
    text: { group: "inline" },
  },
});

const cell = (...content: ReturnType<typeof schema.node>[]) => schema.node("tableCell", null, content);
const paragraph = (text?: string) => schema.node(CORE_EXTENSIONS.PARAGRAPH, null, text ? [schema.text(text)] : []);

describe("isCellEmpty", () => {
  it("treats a cell with only an empty paragraph as empty", () => {
    expect(isCellEmpty(cell(paragraph()))).toBe(true);
  });

  it("treats a cell with text as not empty", () => {
    expect(isCellEmpty(cell(paragraph("Hello")))).toBe(false);
  });

  it("treats a cell holding only an image as not empty", () => {
    const image = schema.node(CORE_EXTENSIONS.CUSTOM_IMAGE, { src: "asset-id" });
    expect(isCellEmpty(cell(image))).toBe(false);
  });

  it("treats a cell holding only a divider as not empty", () => {
    expect(isCellEmpty(cell(schema.node(CORE_EXTENSIONS.HORIZONTAL_RULE)))).toBe(false);
  });
});

it("preserves an image-only row and removes an empty row in the table Delete handler", async () => {
  const editor = new Editor({
    element: document.createElement("div"),
    extensions: [
      CustomStarterKitExtension({ enableHistory: false }),
      Table,
      TableCell,
      TableHeader,
      TableRow,
      CustomImageExtensionConfig,
    ],
    content: `
      <table><tbody>
        <tr><td><p>Keep this row</p></td><td><p></p></td></tr>
        <tr><td><image-component src="asset-id"></image-component></td><td><p></p></td></tr>
        <tr><td><p></p></td><td><p></p></td></tr>
      </tbody></table>
    `,
  });

  try {
    // Let the table plugins finish initializing before the editor can be destroyed.
    await new Promise<void>((resolve) => editor.on("create", () => resolve()));

    const selectRow = (rowIndex: number) => {
      const { doc, tr } = editor.state;
      const table = doc.child(0);
      const firstCell = TableMap.get(table).positionAt(rowIndex, 0, table);
      editor.view.dispatch(tr.setSelection(CellSelection.rowSelection(doc.resolve(1 + firstCell))));
    };

    const table = editor.state.doc.child(0);
    const imageRow = table.child(1);
    expect(imageRow.child(0).child(0).type.name).toBe(CORE_EXTENSIONS.CUSTOM_IMAGE);

    // Exercise Plane's row-deletion shortcut before ProseMirror's cell-clearing fallback.
    selectRow(1);
    handleDeleteKeyOnTable({ editor });

    const tableAfterImageDelete = editor.state.doc.child(0);
    expect(tableAfterImageDelete.childCount).toBe(3);
    expect(tableAfterImageDelete.child(1).eq(imageRow)).toBe(true);

    selectRow(2);
    handleDeleteKeyOnTable({ editor });

    const tableAfterEmptyDelete = editor.state.doc.child(0);
    expect(tableAfterEmptyDelete.childCount).toBe(2);
    expect(tableAfterEmptyDelete.child(0).eq(table.child(0))).toBe(true);
    expect(tableAfterEmptyDelete.child(1).eq(imageRow)).toBe(true);
  } finally {
    editor.destroy();
  }
});
