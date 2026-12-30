/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Editor } from "@tiptap/core";
import { afterEach, describe, expect, it, vi } from "vitest";
import { updateFloatingUIFloaterPosition } from "../floating-ui";

vi.mock("@floating-ui/dom", () => ({
  autoUpdate: () => () => {},
  computePosition: vi.fn(),
  flip: vi.fn(),
  shift: vi.fn(),
}));

const editor = {} as Editor;

describe("updateFloatingUIFloaterPosition", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.body.replaceChildren();
  });

  it("does not re-append a floater that is already on the page", () => {
    const appendChild = vi.spyOn(document.body, "appendChild");
    const element = document.createElement("div");

    updateFloatingUIFloaterPosition(editor, element).cleanup();
    updateFloatingUIFloaterPosition(editor, element).cleanup();

    expect(element.parentElement).toBe(document.body);
    expect(appendChild).toHaveBeenCalledTimes(1);
  });

  it("appends the floater again after it was removed", () => {
    const element = document.createElement("div");

    updateFloatingUIFloaterPosition(editor, element).cleanup();
    element.remove();
    updateFloatingUIFloaterPosition(editor, element).cleanup();

    expect(element.parentElement).toBe(document.body);
  });
});
