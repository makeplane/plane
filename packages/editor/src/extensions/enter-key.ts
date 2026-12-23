/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Extension } from "@tiptap/core";
// plane imports
import type { CommentSubmitShortcut } from "@plane/types";
// constants
import { CORE_EXTENSIONS } from "@/constants/extension";

type EnterKeyExtensionArgs = {
  onEnterKeyPress?: () => void;
  /** Read on every key press, because a mounted editor keeps the extensions it was created with. */
  getSubmitShortcut: () => CommentSubmitShortcut;
};

export const EnterKeyExtension = ({ onEnterKeyPress, getSubmitShortcut }: EnterKeyExtensionArgs) =>
  Extension.create({
    name: CORE_EXTENSIONS.ENTER_KEY,

    addKeyboardShortcuts(this) {
      const submit = () => {
        const { activeDropbarExtensions } = this.editor.storage.utility;

        if (activeDropbarExtensions.length === 0) {
          onEnterKeyPress?.();
          return true;
        }

        return false;
      };

      // A handler that returns false leaves the key to the editor's default behavior.
      return {
        Enter: () => getSubmitShortcut() === "enter" && submit(),
        "Mod-Enter": () => getSubmitShortcut() === "mod_enter" && submit(),
        "Shift-Enter": ({ editor }) =>
          getSubmitShortcut() === "enter" &&
          editor.commands.first(({ commands }) => [
            () => commands.newlineInCode(),
            () => commands.splitListItem(CORE_EXTENSIONS.LIST_ITEM),
            () => commands.splitListItem(CORE_EXTENSIONS.TASK_ITEM),
            () => commands.createParagraphNear(),
            () => commands.liftEmptyBlock(),
            () => commands.splitBlock(),
          ]),
      };
    },
  });
