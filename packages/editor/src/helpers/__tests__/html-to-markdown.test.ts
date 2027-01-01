/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Editor } from "@tiptap/core";
import { TaskItem } from "@tiptap/extension-task-item";
import { TaskList } from "@tiptap/extension-task-list";
import { StarterKit } from "@tiptap/starter-kit";
import { describe, expect, it } from "vitest";
// plane imports
import { convertHTMLToMarkdown } from "@plane/utils";

const toMarkdown = (content: string) => {
  const editor = new Editor({
    element: document.createElement("div"),
    content,
    extensions: [StarterKit, TaskList, TaskItem.configure({ nested: true })],
  });
  const html = editor.getHTML();
  editor.destroy();
  return convertHTMLToMarkdown({ description_html: html, metaData: { file_assets: [], user_mentions: [] } });
};

const taskItem = (checked: boolean, content: string) =>
  `<li data-type="taskItem" data-checked="${checked}">${content}</li>`;
const taskList = (...items: string[]) => `<ul data-type="taskList">${items.join("")}</ul>`;

describe("convertHTMLToMarkdown task lists", () => {
  it("keeps the text of a task on the same line as its checkbox", () => {
    const content = taskList(taskItem(true, "<p>Write docs</p>"), taskItem(false, "<p>Ship it</p>"));

    expect(toMarkdown(content)).toBe("* [x] Write docs\n* [ ] Ship it\n");
  });

  it("converts nested task lists", () => {
    const nested = taskList(taskItem(true, "<p>Draft</p>"), taskItem(false, "<p>Review</p>"));
    const content = taskList(taskItem(false, `<p>Write docs</p>${nested}`));

    expect(toMarkdown(content)).toBe("* [ ] Write docs\n\n  * [x] Draft\n  * [ ] Review\n");
  });

  it("keeps the checkbox of a task without text", () => {
    const content = taskList(
      taskItem(false, "<p>Write docs</p>"),
      taskItem(false, "<p></p>"),
      taskItem(true, "<p>Ship it</p>")
    );

    expect(toMarkdown(content)).toBe("* [ ] Write docs\n\n* [ ]\n\n* [x] Ship it\n");
  });

  it("keeps the paragraphs of a task separate", () => {
    const content = taskList(taskItem(false, "<p>Write docs</p><p>Before Friday</p>"));

    expect(toMarkdown(content)).toBe("* [ ] Write docs\n\n  Before Friday\n");
  });
});
