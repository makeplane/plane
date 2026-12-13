/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Schema } from "@tiptap/pm/model";
import { describe, expect, it } from "vitest";
import { CORE_EXTENSIONS } from "@/constants/extension";
import { isCellEmpty } from "@/extensions/table/table/utilities/helpers";

const schema = new Schema({
  nodes: {
    doc: { content: "tableCell+" },
    tableCell: { content: "block+" },
    [CORE_EXTENSIONS.PARAGRAPH]: { group: "block", content: "inline*" },
    [CORE_EXTENSIONS.CUSTOM_IMAGE]: { group: "block", atom: true, attrs: { src: { default: null } } },
    [CORE_EXTENSIONS.HORIZONTAL_RULE]: { group: "block" },
    text: { group: "inline" },
  },
});

const cell = (...content: ReturnType<typeof schema.node>[]) => schema.node("tableCell", null, content);
const paragraph = (text?: string) => schema.node(CORE_EXTENSIONS.PARAGRAPH, null, text ? [schema.text(text)] : []);

describe("isCellEmpty", () => {
  it("treats a cell with only an empty paragraph as empty", () => {
    expect(isCellEmpty(cell(paragraph()))).toBe(true);
  });

  it("treats a cell with text as not empty", () => {
    expect(isCellEmpty(cell(paragraph("Hello")))).toBe(false);
  });

  it("treats a cell holding only an image as not empty", () => {
    const image = schema.node(CORE_EXTENSIONS.CUSTOM_IMAGE, { src: "asset-id" });
    expect(isCellEmpty(cell(image))).toBe(false);
  });

  it("treats a cell holding only a divider as not empty", () => {
    expect(isCellEmpty(cell(schema.node(CORE_EXTENSIONS.HORIZONTAL_RULE)))).toBe(false);
  });
});
