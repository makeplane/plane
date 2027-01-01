/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { act, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { setLanguage, TranslationProvider } from "@plane/i18n";
import { PlaneToastProvider } from "./plane-toast-provider";
import { setToast } from "./toast-manager";

it("translates an open loading toast when the language changes and preserves custom titles", async () => {
  await setLanguage("en");
  render(
    <TranslationProvider>
      <PlaneToastProvider />
    </TranslationProvider>
  );

  act(() => {
    setToast({ type: "loading" });
    setToast({ type: "loading", title: "Exporting" });
  });
  expect(await screen.findByText("Loading...")).toBeDefined();

  await act(() => setLanguage("fr"));
  expect(await screen.findByText("Chargement...")).toBeDefined();
  expect(screen.queryByText("Loading...")).toBeNull();
  expect(screen.getByText("Exporting")).toBeDefined();
});
