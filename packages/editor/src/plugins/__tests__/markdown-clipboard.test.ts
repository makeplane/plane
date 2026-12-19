/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { expect, it } from "vitest";
import { convertHTMLToMarkdown } from "@plane/utils";

it.each([
  ["<p><em><s>Important</s></em></p>", "_~~Important~~_\n"],
  ['<p><em>Read <a href="https://example.org/">the guide</a></em></p>', "_Read [the guide](https://example.org/)_\n"],
  ["<p><i><strong>Important</strong></i></p>", "_**Important**_\n"],
  ["<p><u><strong>Important</strong></u></p>", "**Important**\n"],
])("keeps nested inline formatting when copying %s as Markdown", (descriptionHTML, expectedMarkdown) => {
  const markdown = convertHTMLToMarkdown({
    description_html: descriptionHTML,
    metaData: { file_assets: [], user_mentions: [] },
  });

  expect(markdown).toBe(expectedMarkdown);
});
