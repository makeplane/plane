/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { applyDocumentLanguage, isRtlLanguage } from "./document-language";

describe("isRtlLanguage", () => {
  it.each(["fa", "ar"])("treats %s as right-to-left", (lng) => {
    expect(isRtlLanguage(lng)).toBe(true);
  });

  it.each(["en", "fr", "ru", "tr-TR", "zh-CN", "unknown"])("treats %s as left-to-right", (lng) => {
    expect(isRtlLanguage(lng)).toBe(false);
  });
});

const makeRoot = () => ({ lang: "en", dir: "ltr" });

describe("applyDocumentLanguage", () => {
  it.each(["fa", "ar"])("sets lang and dir=rtl for %s", (lng) => {
    const root = makeRoot();
    applyDocumentLanguage(lng, root);
    expect(root).toEqual({ lang: lng, dir: "rtl" });
  });

  it.each(["en", "tr-TR", "zh-CN"])("sets lang and dir=ltr for %s", (lng) => {
    const root = { lang: "fa", dir: "rtl" };
    applyDocumentLanguage(lng, root);
    expect(root).toEqual({ lang: lng, dir: "ltr" });
  });

  it("switches direction back when moving from Persian to English", () => {
    const root = makeRoot();
    applyDocumentLanguage("fa", root);
    applyDocumentLanguage("en", root);
    expect(root).toEqual({ lang: "en", dir: "ltr" });
  });

  it("does nothing when there is no root element (e.g. during server prerender)", () => {
    expect(() => applyDocumentLanguage("fa", undefined)).not.toThrow();
  });
});
