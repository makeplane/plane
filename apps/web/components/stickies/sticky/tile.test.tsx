/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const store = vi.hoisted(() => ({
  stickies: {
    s1: { id: "s1", description_html: "<p>Buy milk</p><p>Call Sam</p>", background_color: "gray" },
    s2: { id: "s2", description_html: "<p></p>", background_color: "gray" },
  } as Record<string, { id: string; description_html: string; background_color: string }>,
}));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/use-stickies", () => ({ useSticky: () => ({ stickies: store.stickies }) }));
vi.mock("../../editor/sticky-editor/color-palette", () => ({
  STICKY_COLORS_LIST: [{ key: "gray", label: "Gray", backgroundColor: "rgb(1, 2, 3)" }],
}));
vi.mock("./root", () => ({
  StickyNote: ({ stickyId, onClose }: { stickyId: string; onClose?: () => void }) => (
    <div data-testid="sticky-note" data-sticky-id={stickyId}>
      <button type="button" onClick={onClose}>
        close note
      </button>
    </div>
  ),
}));

import { StickyTile } from "./tile";

const setTextBox = (scrollHeight: number, clientHeight: number) => {
  vi.spyOn(Element.prototype, "scrollHeight", "get").mockReturnValue(scrollHeight);
  vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(clientHeight);
};

describe("a sticky tile on the Home page", () => {
  beforeEach(() => setTextBox(100, 100));
  afterEach(() => vi.restoreAllMocks());

  it("is a small square with the text of the sticky", () => {
    render(<StickyTile stickyId="s1" workspaceSlug="acme" />);

    const tile = screen.getByRole("button", { name: /Buy milk/ });
    expect(tile.className).toContain("aspect-square");
    expect(tile.textContent).toContain("Buy milk");
    expect(tile.textContent).toContain("Call Sam");
    expect(tile.style.backgroundColor).toBe("rgb(1, 2, 3)");
  });

  it("fades the bottom when the text is longer than the square", () => {
    setTextBox(300, 100);
    render(<StickyTile stickyId="s1" workspaceSlug="acme" />);

    expect(screen.getByRole("button", { name: /Buy milk/ }).getAttribute("data-overflowing")).toBe("true");
  });

  it("does not fade text that fits", () => {
    render(<StickyTile stickyId="s1" workspaceSlug="acme" />);

    expect(screen.getByRole("button", { name: /Buy milk/ }).getAttribute("data-overflowing")).toBe("false");
  });

  it("opens the sticky bigger when clicked, and closes it again", () => {
    render(<StickyTile stickyId="s1" workspaceSlug="acme" />);
    expect(screen.queryByTestId("sticky-note")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /Buy milk/ }));
    expect(screen.getByTestId("sticky-note").getAttribute("data-sticky-id")).toBe("s1");

    fireEvent.click(screen.getByText("close note"));
    expect(screen.queryByTestId("sticky-note")).toBeNull();
  });

  it("can be opened while empty, so a new sticky can be written", () => {
    render(<StickyTile stickyId="s2" workspaceSlug="acme" />);

    fireEvent.click(screen.getByRole("button", { name: "stickies.title" }));
    expect(screen.getByTestId("sticky-note")).toBeTruthy();
  });
});
