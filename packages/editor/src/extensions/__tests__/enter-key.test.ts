/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Editor, Extension } from "@tiptap/core";
import { TaskItem } from "@tiptap/extension-task-item";
import { TaskList } from "@tiptap/extension-task-list";
import { StarterKit } from "@tiptap/starter-kit";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { CommentSubmitShortcut } from "@plane/types";
import { EnterKeyExtension } from "../enter-key";

const activeDropbarExtensions: string[] = [];
const UtilityStorage = Extension.create({ name: "utility", addStorage: () => ({ activeDropbarExtensions }) });

let editor: Editor;
let shortcut: CommentSubmitShortcut;
const onSubmit = vi.fn();

const press = (modifiers: KeyboardEventInit = {}) =>
  editor.view.dom.dispatchEvent(
    new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true, ...modifiers })
  );
// ProseMirror resolves "Mod" to Ctrl outside macOS, which is what happy-dom reports.
const mod = { ctrlKey: true };

beforeEach(() => {
  onSubmit.mockClear();
  activeDropbarExtensions.length = 0;
  editor = new Editor({
    element: document.createElement("div"),
    content: "<p>hello</p>",
    extensions: [
      StarterKit,
      TaskList,
      TaskItem,
      UtilityStorage,
      EnterKeyExtension({ onEnterKeyPress: onSubmit, getSubmitShortcut: () => shortcut }),
    ],
  });
  editor.commands.setTextSelection(6);
});

afterEach(() => editor.destroy());

describe("EnterKeyExtension", () => {
  it("submits on Enter only, when the shortcut is enter", () => {
    shortcut = "enter";
    press();
    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(editor.getHTML()).toBe("<p>hello</p>");

    press({ shiftKey: true });
    expect(editor.getHTML()).toBe("<p>hello</p><p></p>");
    press(mod);
    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it("submits on Mod+Enter only, when the shortcut is mod_enter", () => {
    shortcut = "mod_enter";
    press(mod);
    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(editor.getHTML()).toBe("<p>hello</p>");

    press();
    expect(editor.getHTML()).toBe("<p>hello</p><p></p>");
    press({ shiftKey: true });
    expect(editor.getHTML()).toBe("<p>hello</p><p><br></p>");
    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it("follows a shortcut changed after the editor was created", () => {
    shortcut = "enter";
    press();
    expect(onSubmit).toHaveBeenCalledTimes(1);

    shortcut = "mod_enter";
    press();
    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(editor.getHTML()).toBe("<p>hello</p><p></p>");
    press(mod);
    expect(onSubmit).toHaveBeenCalledTimes(2);
  });

  it.each([
    ["enter", {}],
    ["mod_enter", mod],
  ] as const)("does not submit while a dropdown is open (%s)", (value, modifiers) => {
    shortcut = value;
    activeDropbarExtensions.push("mention");
    press(modifiers);
    expect(onSubmit).not.toHaveBeenCalled();
  });
});
