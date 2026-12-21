/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { EmojiReaction } from "./emoji-reaction";

describe("EmojiReaction tooltip", () => {
  // Callers pass the emoji already converted from its stored code (e.g. "128077" -> "👍").
  it("shows the emoji next to the users who reacted", async () => {
    const user = userEvent.setup();
    render(<EmojiReaction emoji="👍" count={2} users={["Alice", "Bob"]} />);

    await user.hover(screen.getByRole("button", { name: /👍/ }));

    expect(await screen.findByText("👍: Alice, Bob")).toBeDefined();
  });

  it("keeps the emoji when the user list is truncated", async () => {
    const user = userEvent.setup();
    const users = ["Ann", "Ben", "Cal", "Dee", "Eve", "Fay", "Gus"];
    render(<EmojiReaction emoji="🎉" count={users.length} users={users} />);

    await user.hover(screen.getByRole("button", { name: /🎉/ }));

    expect(await screen.findByText("🎉: Ann, Ben, Cal, Dee, Eve and 2 more")).toBeDefined();
  });

  it("renders no tooltip when nobody has reacted", async () => {
    const user = userEvent.setup();
    render(<EmojiReaction emoji="👍" count={0} users={[]} />);

    await user.hover(screen.getByRole("button", { name: /👍/ }));

    expect(screen.queryByRole("tooltip")).toBeNull();
  });
});
