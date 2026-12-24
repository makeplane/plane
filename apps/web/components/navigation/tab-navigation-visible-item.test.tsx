/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("./underline-tab-link", () => ({
  UnderlineTabLink: ({ label }: { label: string }) => <a href="/">{label}</a>,
}));

const { TabNavigationVisibleItem } = await import("./tab-navigation-visible-item");

const item = { key: "chat", i18n_key: "chat.menu", href: "/chat" };

describe("TabNavigationVisibleItem", () => {
  it("shows how many messages wait behind the tab", () => {
    const view = render(
      <TabNavigationVisibleItem
        item={{ ...item, badge: 3 } as never}
        tabPreferences={{ defaultTab: "", hiddenTabs: [] }}
        onToggleDefault={vi.fn()}
        onHide={vi.fn()}
      />
    );

    expect(view.getByText("3")).toBeTruthy();
  });
});
