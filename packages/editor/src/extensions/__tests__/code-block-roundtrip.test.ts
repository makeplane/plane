/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { JSONContent } from "@tiptap/core";
import { Editor } from "@tiptap/core";
import { afterEach, describe, expect, it } from "vitest";
import { CustomCodeInlineExtension } from "../code-inline";
import { CustomCodeBlockExtensionWithoutProps } from "../code/without-props";
import { CustomMarkdownExtension } from "../markdown";
import { CustomStarterKitExtension } from "../starter-kit";

const extensions = [
  CustomStarterKitExtension({ enableHistory: false }),
  CustomCodeBlockExtensionWithoutProps,
  CustomCodeInlineExtension,
  CustomMarkdownExtension,
];

const createEditor = (content?: string) => new Editor({ extensions, content });

const summarize = (editor: Editor) => {
  const content = editor.getJSON().content as JSONContent[] | undefined;
  return content?.map((node) => ({
    type: node.type,
    text: node.content?.map((child) => child.text ?? "").join("") ?? "",
    marks: node.content?.flatMap((child) => child.marks?.map((mark) => mark.type) ?? []) ?? [],
  }));
};

const commentDocument: JSONContent = {
  type: "doc",
  content: [
    { type: "codeBlock", content: [{ type: "text", text: "abc\ndef" }] },
    { type: "paragraph", content: [{ type: "text", text: "or" }] },
    { type: "codeBlock", content: [{ type: "text", text: "ghi\njkl" }] },
  ],
};

const savedComment = [
  { type: "codeBlock", text: "abc\ndef", marks: [] },
  { type: "paragraph", text: "or", marks: [] },
  { type: "codeBlock", text: "ghi\njkl", marks: [] },
];

describe("code block comment round trip", () => {
  const editors: Editor[] = [];

  afterEach(() => {
    editors.splice(0).forEach((editor) => editor.destroy());
  });

  const editor = (content?: string) => {
    const created = createEditor(content);
    editors.push(created);
    return created;
  };

  const savedHTML = () => {
    const source = editor();
    source.commands.setContent(commentDocument);
    return source.getHTML();
  };

  it("keeps both lines when reopening the HTML the API stores", () => {
    const stored = `<pre class="" data-id="48a095f8-c2ec-478f-ada0-ef24c077fbce"><code>abc
def</code></pre><p class="editor-paragraph-block" data-id="4c4e7a99-1777-4311-97b1-6794993010f1">or</p><pre class="" data-id="55f31bd6-769d-4f78-ba02-8226e66cd38e"><code>ghi
jkl</code></pre><p class="editor-paragraph-block" data-id="22ca5719-6fb6-4ca3-8391-96d2011b298f"></p>`;
    expect(summarize(editor(stored))).toEqual([...savedComment, { type: "paragraph", text: "", marks: [] }]);
  });

  it("keeps both lines of every code block when a saved comment is opened", () => {
    expect(summarize(editor(savedHTML()))).toEqual(savedComment);
  });

  it("keeps both lines of every code block when saved HTML is set on an open editor", () => {
    const open = editor("<p></p>");
    open.commands.setContent(savedHTML(), { emitUpdate: false, parseOptions: { preserveWhitespace: true } });
    expect(summarize(open)).toEqual(savedComment);
  });

  it("keeps a list when saved HTML is reopened", () => {
    const source = editor();
    source.commands.setContent({
      type: "doc",
      content: [
        {
          type: "bulletList",
          content: [
            {
              type: "listItem",
              content: [{ type: "paragraph", content: [{ type: "text", text: "one" }] }],
            },
          ],
        },
      ],
    });
    const saved = editor(source.getHTML());
    expect(saved.getJSON()).toEqual(source.getJSON());
  });

  it("keeps a markdown autolink instead of treating it as editor HTML", () => {
    const open = editor();
    open.commands.setContent("<https://example.com>");
    expect(open.getText()).toContain("https://example.com");

    const email = editor("<user@example.com>");
    expect(email.getText()).toContain("user@example.com");
  });

  it("still parses markdown that is not editor HTML", () => {
    const open = editor();
    open.commands.setContent("# Hello\n\nuse `jkl`");
    expect(summarize(open)?.slice(0, 2)).toEqual([
      { type: "heading", text: "Hello", marks: [] },
      { type: "paragraph", text: "use jkl", marks: ["code"] },
    ]);
  });
});
