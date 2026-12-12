/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Editor } from "@tiptap/core";
import StarterKit from "@tiptap/starter-kit";
import { describe, expect, it } from "vitest";
// extensions
import { Table, TableCell, TableHeader, TableRow } from "@/extensions/table";
// helpers
import { insertTableCommand } from "../editor-commands";

const buildEditor = (content: string) => {
  const element = document.createElement("div");
  document.body.appendChild(element);
  return new Editor({
    element,
    extensions: [StarterKit, Table, TableRow, TableHeader, TableCell],
    content,
  });
};

const blockNames = (editor: Editor) => {
  const names: string[] = [];
  editor.state.doc.forEach((node) => names.push(node.type.name));
  return names;
};

describe("insertTableCommand", () => {
  it("keeps a code block intact and puts the table after it", () => {
    const editor = buildEditor("<pre><code>x 1</code></pre>");

    // caret inside the code block
    editor.commands.setTextSelection(2);
    insertTableCommand(editor);

    const [first, second] = blockNames(editor);
    expect(first).toBe("codeBlock");
    expect(second).toBe("table");
    expect(editor.state.doc.firstChild?.textContent).toBe("x 1");

  });

  it("keeps a heading intact and puts the table after it", () => {
    const editor = buildEditor("<h1>My heading</h1>");

    editor.commands.setTextSelection(2);
    insertTableCommand(editor);

    const [first, second] = blockNames(editor);
    expect(first).toBe("heading");
    expect(second).toBe("table");
    expect(editor.state.doc.firstChild?.attrs.level).toBe(1);
    expect(editor.state.doc.firstChild?.textContent).toBe("My heading");

  });

  it("still inserts the table from inside a paragraph", () => {
    const editor = buildEditor("<p>some text</p>");

    editor.commands.setTextSelection(2);
    insertTableCommand(editor);

    expect(blockNames(editor)).toContain("table");
    expect(editor.state.doc.textContent).toContain("some text");

  });
});
