/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ImageDownloadAction } from "../custom-image/components/toolbar/download";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

describe("ImageDownloadAction", () => {
  const open = vi.spyOn(window, "open").mockImplementation(() => null);

  afterEach(() => {
    open.mockClear();
    document.body.replaceChildren();
  });

  it("opens the stored image URL without giving the new page window.opener", () => {
    const container = document.createElement("div");
    document.body.appendChild(container);
    const root = createRoot(container);
    act(() => root.render(createElement(ImageDownloadAction, { src: "https://evil.example/cat.png" })));

    act(() => container.querySelector<HTMLButtonElement>('button[aria-label="Download image"]')?.click());

    expect(open).toHaveBeenCalledWith("https://evil.example/cat.png", "_blank", "noopener,noreferrer");
    act(() => root.unmount());
  });
});
