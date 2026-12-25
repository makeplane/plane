/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { convertHTMLToMarkdown } from "@plane/utils";
import { describe, expect, it } from "vitest";

const metaData = {
  file_assets: [],
  user_mentions: [],
};

describe("convertHTMLToMarkdown", () => {
  it("escapes pipe characters inside table cells", () => {
    const description_html =
      "<table><tbody><tr><th><p>Flag</p></th><th><p>Meaning</p></th></tr>" +
      "<tr><td><p>a | b</p></td><td><p>either</p></td></tr></tbody></table>";

    const markdown = convertHTMLToMarkdown({ description_html, metaData });

    expect(markdown).toContain("| a \\| b | either");
    expect(markdown).not.toContain("| a | b |");
  });

  it("escapes cell text that already contains a backslash before a pipe", () => {
    const description_html =
      "<table><tbody><tr><th><p>Flag</p></th><th><p>Meaning</p></th></tr>" +
      "<tr><td><p>a \\| b</p></td><td><p>either</p></td></tr></tbody></table>";

    const markdown = convertHTMLToMarkdown({ description_html, metaData });
    const row = markdown.split("\n").find((line) => line.startsWith("| a "));

    expect(row).toBe("| a \\\\\\| b | either  |");
  });

  it("escapes a backslash run that spans adjacent inline wrappers", () => {
    const description_html =
      "<table><tbody><tr><th><p>Flag</p></th><th><p>Meaning</p></th></tr>" +
      "<tr><td><span>a \\</span><span>| b</span></td><td><p>either</p></td></tr></tbody></table>";

    const markdown = convertHTMLToMarkdown({ description_html, metaData });
    const row = markdown.split("\n").find((line) => line.startsWith("| a "));

    expect(row).toBe("| a \\\\\\| b | either  |");
  });

  it("leaves inline code pipes to the Markdown table serializer", () => {
    for (const code_html of ["<code>a | b</code>", "<code>a \\| b</code>"]) {
      const description_html =
        "<table><tbody><tr><th><p>Flag</p></th><th><p>Meaning</p></th></tr>" +
        `<tr><td>${code_html}</td><td><p>either</p></td></tr></tbody></table>`;

      const markdown = convertHTMLToMarkdown({ description_html, metaData });
      const row = markdown.split("\n").find((line) => line.startsWith("| `"));

      expect(row).toBe("| `a \\| b` | either  |");
    }
  });

  it("leaves pipe characters outside tables unchanged", () => {
    const markdown = convertHTMLToMarkdown({ description_html: "<p>a | b</p>", metaData });

    expect(markdown).toBe("a | b\n");
  });
});
