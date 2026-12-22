/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { EmojiReaction, EmojiReactionGroup } from "./emoji-reaction";

vi.mock("@plane/i18n", async () => {
  const { common } = (await import("../../../i18n/src/locales/en/common.json")).default;
  const lookup = (key: string): unknown =>
    key
      .replace(/^common\./, "")
      .split(".")
      .reduce<unknown>((node, part) => (node as Record<string, unknown> | undefined)?.[part], common);
  return {
    useTranslation: () => ({
      t: (key: string, params: Record<string, string | number> = {}) => {
        const template = lookup(key);
        return typeof template === "string"
          ? template.replace(/\{(\w+)\}/g, (_, name: string) => String(params[name]))
          : key;
      },
    }),
  };
});

vi.mock("@makeplane/propel/components/tooltip", () => ({
  Tooltip: ({ label, children }: { label: string; children: ReactNode }) => (
    <div data-testid="tooltip" data-label={label}>
      {children}
    </div>
  ),
}));

describe("EmojiReaction", () => {
  it("shows the emoji and the reacting users in the tooltip", () => {
    render(<EmojiReaction emoji="👍" count={2} users={["Alice", "Bob"]} />);

    expect(screen.getByTestId("tooltip").getAttribute("data-label")).toBe("👍: Alice, Bob");
  });

  it("summarises users beyond the first five", () => {
    render(<EmojiReaction emoji="🎉" count={7} users={["A", "B", "C", "D", "E", "F", "G"]} />);

    expect(screen.getByTestId("tooltip").getAttribute("data-label")).toBe("🎉: A, B, C, D, E and 2 more");
  });
});

describe("EmojiReactionGroup", () => {
  const users = ["A", "B", "C", "D", "E", "F", "G"];

  it("counts the users beyond the ones listed in the tooltip", () => {
    render(<EmojiReactionGroup reactions={[{ emoji: "🎉", count: 7, users }]} showAddButton={false} />);

    expect(screen.getByTestId("tooltip").getAttribute("data-label")).toBe("🎉: A, B, C, D, E and 2 more");
  });

  it("lists as many users as maxDisplayUsers allows", () => {
    render(
      <EmojiReactionGroup reactions={[{ emoji: "🎉", count: 7, users }]} showAddButton={false} maxDisplayUsers={3} />
    );

    expect(screen.getByTestId("tooltip").getAttribute("data-label")).toBe("🎉: A, B, C and 4 more");
  });
});
