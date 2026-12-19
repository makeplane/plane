/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { stickyPreviewText } from "./preview-text";

describe("stickyPreviewText", () => {
  it("puts each paragraph and list item on its own line", () => {
    expect(stickyPreviewText("<p>Hello</p><p>World</p>")).toBe("Hello\nWorld");
    expect(stickyPreviewText("<ul><li>a</li><li>b</li></ul>")).toBe("a\nb");
  });

  it("turns a line break into a new line", () => {
    expect(stickyPreviewText("<p>one<br>two</p>")).toBe("one\ntwo");
  });

  it("drops the markup and keeps the words", () => {
    expect(stickyPreviewText("<p><strong>Bold</strong> and <em>soft</em></p>")).toBe("Bold and soft");
  });

  it("is empty for an empty sticky", () => {
    expect(stickyPreviewText(undefined)).toBe("");
    expect(stickyPreviewText("")).toBe("");
    expect(stickyPreviewText("<p></p>")).toBe("");
  });

  it("never lets a script or a style through", () => {
    expect(stickyPreviewText("<p>safe</p><script>alert(1)</script><style>p{}</style>")).toBe("safe");
  });
});
