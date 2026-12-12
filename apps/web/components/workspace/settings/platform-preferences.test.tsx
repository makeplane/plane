/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const templateSwitcherSpy = vi.fn();
const languageSwitcherSpy = vi.fn();

vi.mock("@/components/appearance", () => ({
  PlatformTemplateSwitcher: (props: unknown) => {
    templateSwitcherSpy(props);
    return <div data-testid="template-switcher" />;
  },
  LanguageSwitcher: (props: unknown) => {
    languageSwitcherSpy(props);
    return <div data-testid="language-switcher" />;
  },
}));

import { WorkspacePlatformPreferences } from "./platform-preferences";

describe("WorkspacePlatformPreferences", () => {
  it("renders the template and language controls", () => {
    const { getByTestId } = render(<WorkspacePlatformPreferences />);

    expect(getByTestId("template-switcher")).toBeTruthy();
    expect(getByTestId("language-switcher")).toBeTruthy();
    expect(templateSwitcherSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        option: expect.objectContaining({ title: "templates" }),
      })
    );
    expect(languageSwitcherSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        option: expect.objectContaining({ description: "language_setting" }),
      })
    );
  });
});
