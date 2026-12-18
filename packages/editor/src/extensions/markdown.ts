/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { commands } from "@tiptap/core";
import { Markdown } from "tiptap-markdown";

/**
 * Stored editor documents are HTML. tiptap-markdown sends every string through
 * markdown-it, whose HTML-block rule closes a `<pre>` on the line that contains
 * `</pre>`. A following code block starts on that same line, so its last line is
 * left outside the block and parsed as inline code.
 */
function isEditorHTML(content: unknown): content is string {
  return typeof content === "string" && content.trimStart().startsWith("<");
}

export const CustomMarkdownExtension = Markdown.extend({
  onBeforeCreate(event) {
    const original = this.editor.options.content;
    this.parent?.(event);
    if (isEditorHTML(original)) {
      this.editor.options.content = original;
    }
  },

  addCommands() {
    const markdownCommands = this.parent?.();

    return {
      ...markdownCommands,
      setContent: (content, options) => (props) => {
        if (isEditorHTML(content)) {
          return commands.setContent(content, options)(props);
        }
        return markdownCommands?.setContent?.(content, options)?.(props) ?? false;
      },
      insertContentAt: (position, value, options) => (props) => {
        if (isEditorHTML(value)) {
          return commands.insertContentAt(position, value, options)(props);
        }
        return markdownCommands?.insertContentAt?.(position, value, options)?.(props) ?? false;
      },
    };
  },
}).configure({
  html: true,
  transformCopiedText: false,
  transformPastedText: true,
  breaks: true,
});
