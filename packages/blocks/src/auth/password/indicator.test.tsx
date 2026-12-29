/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { act, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { E_PASSWORD_STRENGTH } from "@plane/constants";
import { setLanguage, TranslationProvider } from "@plane/i18n";
import { getStrengthInfo } from "./helper";
import { PasswordStrengthIndicator } from "./indicator";

it("keeps the original messages for callers without a translator", () => {
  expect(getStrengthInfo(E_PASSWORD_STRENGTH.EMPTY).message).toBe("Please enter your password");
  expect(getStrengthInfo(E_PASSWORD_STRENGTH.LENGTH_NOT_VALID).message).toBe("Password is too short");
  expect(getStrengthInfo(E_PASSWORD_STRENGTH.STRENGTH_NOT_VALID).message).toBe("Password is weak");
  expect(getStrengthInfo(E_PASSWORD_STRENGTH.STRENGTH_VALID).message).toBe("Password is strong");
});

it("updates short password feedback when the language changes", async () => {
  await setLanguage("id");
  try {
    render(
      <TranslationProvider>
        <PasswordStrengthIndicator password="abc" showCriteria={false} />
      </TranslationProvider>
    );
    expect(await screen.findByText("Password terlalu pendek")).toBeDefined();
    await act(() => setLanguage("tr-TR"));
    expect(await screen.findByText("Şifre çok kısa")).toBeDefined();
  } finally {
    await act(() => setLanguage("en"));
  }
});
