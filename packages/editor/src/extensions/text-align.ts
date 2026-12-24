/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { TextAlign } from "@tiptap/extension-text-align";

export type TTextAlign = "left" | "center" | "right";

export const CustomTextAlignExtension = TextAlign.extend({
  addGlobalAttributes() {
    const groups = this.parent?.() ?? [];
    for (const { attributes } of groups) {
      // stored values are not limited to the alignments, so only those are written to the style
      attributes.textAlign!.renderHTML = ({ textAlign }) =>
        this.options.alignments.includes(textAlign) ? { style: `text-align: ${textAlign}` } : {};
    }
    return groups;
  },
}).configure({
  alignments: ["left", "center", "right"],
  types: ["heading", "paragraph"],
});
