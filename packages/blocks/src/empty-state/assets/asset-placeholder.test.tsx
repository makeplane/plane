/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { HORIZONTAL_STACK_ASSETS, ILLUSTRATION_ASSETS, VERTICAL_STACK_ASSETS } from "./asset-registry";

const sizeOf = (svg: Element | null) => ["width", "height", "viewBox", "class"].map((name) => svg?.getAttribute(name));

// jsdom runs no layout, so compare what sizes the svg. A different size would move the text below it.
describe("empty-state illustration placeholders", () => {
  for (const [name, registry] of Object.entries({
    horizontal: HORIZONTAL_STACK_ASSETS,
    vertical: VERTICAL_STACK_ASSETS,
    illustration: ILLUSTRATION_ASSETS,
  })) {
    it.each(Object.entries(registry))(`holds the size of the ${name} "%s" illustration`, async (_key, Illustration) => {
      const { container } = render(<Illustration className="asset-size" />);
      const placeholder = container.querySelector("svg:empty");
      expect(placeholder).not.toBeNull();
      const placeholderSize = sizeOf(placeholder);

      await waitFor(() => expect(container.querySelector("svg:not(:empty)")).not.toBeNull());
      expect(sizeOf(container.querySelector("svg:not(:empty)"))).toEqual(placeholderSize);
    });
  }
});
