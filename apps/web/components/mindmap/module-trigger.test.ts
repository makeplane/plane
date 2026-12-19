/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { applyModulePick, filterModules, findModuleTrigger } from "./module-trigger";

describe("findModuleTrigger", () => {
  it("finds a bang after whitespace", () => {
    expect(findModuleTrigger("a !au", 5)).toEqual({ start: 2, query: "au" });
  });
  it("finds a lone bang at the start", () => {
    expect(findModuleTrigger("!", 1)).toEqual({ start: 0, query: "" });
  });
  it("ignores a bang inside a word", () => {
    expect(findModuleTrigger("a!b", 3)).toBeNull();
  });
  it("returns null when the caret is before the bang", () => {
    expect(findModuleTrigger("a !au", 1)).toBeNull();
    expect(findModuleTrigger("a !au", 2)).toBeNull();
  });
  it("returns null when whitespace sits between bang and caret", () => {
    expect(findModuleTrigger("!au x", 5)).toBeNull();
  });
  it("clamps a caret out of range", () => {
    expect(findModuleTrigger("!ab", 99)).toEqual({ start: 0, query: "ab" });
    expect(findModuleTrigger("!ab", -4)).toBeNull();
    expect(findModuleTrigger("", 0)).toBeNull();
  });
});

describe("applyModulePick", () => {
  it("removes the trigger text and tidies a doubled space", () => {
    expect(applyModulePick("a !au b", { start: 2 }, 5)).toBe("a b");
  });
  it("keeps the text after the caret", () => {
    expect(applyModulePick("!xyztail", { start: 0 }, 4)).toBe("tail");
  });
  it("treats a NaN caret as the trigger start", () => {
    expect(applyModulePick("a !au", { start: 2 }, Number.NaN)).toBe("a !au");
  });
  it("handles a trigger at the end", () => {
    expect(applyModulePick("a !au", { start: 2 }, 5)).toBe("a ");
  });
});

describe("filterModules", () => {
  const mods = [{ name: "پروژه علی" }, { name: "Auth" }, { name: "Billing" }];
  it("returns all for an empty query", () => {
    expect(filterModules(mods, "")).toEqual(mods);
  });
  it("matches case-insensitively", () => {
    expect(filterModules(mods, "AUT")).toEqual([{ name: "Auth" }]);
  });
  it("matches Arabic yeh against Persian yeh", () => {
    expect(filterModules(mods, "علي")).toEqual([{ name: "پروژه علی" }]);
  });
  it("matches Arabic kaf against Persian kaf", () => {
    expect(filterModules([{ name: "کار" }], "كار")).toEqual([{ name: "کار" }]);
  });
  it("returns an empty list when nothing matches", () => {
    expect(filterModules(mods, "zzz")).toEqual([]);
  });
});
