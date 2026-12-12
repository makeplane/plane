/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthFooter } from "./footer";

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

afterEach(cleanup);

describe("the sign-in footer", () => {
  it("lets a visitor reach the source of what they are using", () => {
    render(<AuthFooter />);
    const link = screen.getByRole("link", { name: "source_code" });
    expect(link.getAttribute("href")).toBe("https://github.com/binesh-corp/plane");
    expect(link.getAttribute("target")).toBe("_blank");
  });

  it("claims no customers the product does not have", () => {
    const { container } = render(<AuthFooter />);
    expect(container.textContent).not.toMatch(/teams building/i);
    expect(container.querySelector("svg")).toBeNull();
  });
});
