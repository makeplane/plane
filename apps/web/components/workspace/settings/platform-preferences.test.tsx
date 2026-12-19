/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const languageSwitcherSpy = vi.fn();

vi.mock("@/components/appearance", () => ({
  LanguageSwitcher: (props: unknown) => {
    languageSwitcherSpy(props);
    return <div data-testid="language-switcher" />;
  },
}));

import { WorkspacePlatformPreferences } from "./platform-preferences";

describe("WorkspacePlatformPreferences", () => {
  it("renders the language control and no template choice", () => {
    const { getByTestId, queryByTestId } = render(<WorkspacePlatformPreferences />);

    expect(getByTestId("language-switcher")).toBeTruthy();
    expect(queryByTestId("template-switcher")).toBeNull();
    expect(languageSwitcherSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        option: expect.objectContaining({ description: "language_setting" }),
      })
    );
  });
});
