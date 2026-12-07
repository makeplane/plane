/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DescriptionOverflow } from "./description-overflow";

const session = vi.hoisted(() => ({ userId: "alice" }));
vi.mock("@/hooks/store/user", () => ({
  useUser: () => ({ data: { id: session.userId } }),
}));
vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

function renderDescription() {
  return render(
    <DescriptionOverflow>
      <textarea aria-label="Work item description" />
    </DescriptionOverflow>
  );
}

beforeEach(() => {
  session.userId = "alice";
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      disconnect() {}
    }
  );
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue(new DOMRect(0, 0, 300, 230));
});

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("work item description expansion", () => {
  it("remembers explicit expansion and collapse on reopening", () => {
    const original = renderDescription();
    fireEvent.click(screen.getByRole("button", { name: "show_all" }));
    original.unmount();

    const reopened = renderDescription();
    fireEvent.click(screen.getByRole("button", { name: "show_less" }));
    reopened.unmount();

    renderDescription();
    expect(screen.getByRole("button", { name: "show_all" }).getAttribute("aria-expanded")).toBe("false");
  });

  it("keeps focus-driven expansion temporary", () => {
    const original = renderDescription();
    fireEvent.focus(screen.getByRole("textbox", { name: "Work item description" }));
    expect(screen.getByRole("button", { name: "show_less" }).getAttribute("aria-expanded")).toBe("true");
    original.unmount();

    renderDescription();
    expect(screen.getByRole("button", { name: "show_all" }).getAttribute("aria-expanded")).toBe("false");
  });

  it("isolates the saved choice by account", () => {
    const original = renderDescription();
    fireEvent.click(screen.getByRole("button", { name: "show_all" }));
    original.unmount();
    session.userId = "bob";

    renderDescription();
    expect(screen.getByRole("button", { name: "show_all" }).getAttribute("aria-expanded")).toBe("false");
  });
});
