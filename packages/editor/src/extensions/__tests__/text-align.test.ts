/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { generateHTML } from "@tiptap/html";
import { describe, expect, it } from "vitest";
import { CoreEditorExtensionsWithoutProps } from "../core-without-props";

describe("text alignment in rendered HTML", () => {
  // inline styles of a paragraph and a heading that carry the given alignment
  const renderedStyles = (textAlign: string) => {
    const content = [{ type: "text", text: "text" }];
    const html = generateHTML(
      {
        type: "doc",
        content: [
          { type: "paragraph", attrs: { textAlign }, content },
          { type: "heading", attrs: { level: 1, textAlign }, content },
        ],
      },
      CoreEditorExtensionsWithoutProps
    );
    return [...new DOMParser().parseFromString(html, "text/html").querySelectorAll("p, h1")].map(
      (element) => element.getAttribute("style") ?? ""
    );
  };

  it("writes the configured alignments", () => {
    for (const textAlign of ["left", "center", "right"]) {
      expect(renderedStyles(textAlign)).toEqual(Array(2).fill(expect.stringContaining(`text-align: ${textAlign}`)));
    }
  });

  it("writes no style for any other value", () => {
    expect(renderedStyles("left; display: none")).toEqual(["", ""]);
  });
});
