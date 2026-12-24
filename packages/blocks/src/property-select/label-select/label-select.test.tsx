/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { LabelSelect } from "./label-select";

const searchForMissingLabel = async (query: string) => {
  const onCreate = vi.fn((name: string) => Promise.resolve({ id: "new", name, color: "#ef4444" }));
  const onChange = vi.fn();
  render(
    <LabelSelect
      getValues={() => Promise.resolve({ results: [] })}
      value={[]}
      onChange={onChange}
      variant="select-md"
      placeholder="Labels"
      createLabel={{ canCreate: true, onCreate }}
    />
  );
  const user = userEvent.setup();
  await user.click(screen.getByText("Labels"));
  const input = await screen.findByPlaceholderText("Search labels...");
  await user.type(input, query);
  await screen.findByRole("button", { name: /add/i });
  return { input, onChange, onCreate };
};

describe("LabelSelect label creation", () => {
  it("creates and selects the searched label on Enter", async () => {
    const { input, onChange, onCreate } = await searchForMissingLabel("バグ");
    fireEvent.keyDown(input, { key: "Enter" });
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(["new"]));
    expect(onCreate).toHaveBeenCalledExactlyOnceWith("バグ");
  });

  // Safari ends the composition before the keydown, so there only the key code 229 tells
  it.each([
    ["isComposing", { isComposing: true }],
    ["key code 229", { keyCode: 229 }],
  ])("ignores an Enter that confirms IME text (%s)", async (_signal, init) => {
    // "ログ" is already confirmed, so its create row is showing while "イン" is still being composed
    const { input, onCreate } = await searchForMissingLabel("ログ");
    fireEvent.compositionStart(input);
    fireEvent.change(input, { target: { value: "ログイン" } });
    fireEvent.keyDown(input, { key: "Enter", ...init });
    expect(onCreate).not.toHaveBeenCalled();
  });
});
