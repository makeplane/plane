/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { afterEach, describe, expect, it, vi } from "vitest";
import { handleFrameMouseDown } from "./frame-mouse";

const event = (target: Element, over: Partial<{ button: number; defaultPrevented: boolean }> = {}) => ({
  button: 0,
  defaultPrevented: false,
  target,
  preventDefault: vi.fn(),
  ...over,
});

describe("handleFrameMouseDown", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("blurs the focused field when the background is pressed", () => {
    document.body.innerHTML = `<input id="field" /><div id="bg"></div>`;
    const field = document.getElementById("field") as HTMLInputElement;
    field.focus();
    const e = event(document.getElementById("bg")!);

    handleFrameMouseDown(e);

    expect(e.preventDefault).toHaveBeenCalled();
    expect(document.activeElement).not.toBe(field);
  });

  it("leaves the focused field alone when a child already handled the press (module picker option)", () => {
    document.body.innerHTML = `<input id="field" /><button id="option">Auth</button>`;
    const field = document.getElementById("field") as HTMLInputElement;
    field.focus();
    const e = event(document.getElementById("option")!, { defaultPrevented: true });

    handleFrameMouseDown(e);

    expect(document.activeElement).toBe(field);
  });

  it("ignores presses inside an input", () => {
    document.body.innerHTML = `<input id="field" />`;
    const e = event(document.getElementById("field")!);

    handleFrameMouseDown(e);

    expect(e.preventDefault).not.toHaveBeenCalled();
  });
});
