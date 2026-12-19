/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { getSchema } from "@tiptap/core";
import { StarterKit } from "@tiptap/starter-kit";
import { expect, it } from "vitest";
import { customFindSuggestionMatch } from "../find-suggestion-match";

it("matches an emoji shortcode immediately after a hard break", () => {
  const schema = getSchema([StarterKit]);
  const firstLine = schema.text("Hello");
  const hardBreak = schema.node("hardBreak");
  const shortcode = ":smile";
  const doc = schema.node("doc", null, [
    schema.node("paragraph", null, [firstLine, hardBreak, schema.text(shortcode)]),
  ]);
  const from = 1 + firstLine.nodeSize + hardBreak.nodeSize;
  const to = from + shortcode.length;

  expect(
    customFindSuggestionMatch({
      char: ":",
      allowSpaces: false,
      allowToIncludeChar: false,
      allowedPrefixes: [" "],
      startOfLine: false,
      $position: doc.resolve(to),
    })
  ).toEqual({ range: { from, to }, query: "smile", text: shortcode });
});
