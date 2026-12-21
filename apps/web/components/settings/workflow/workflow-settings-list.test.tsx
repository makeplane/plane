/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { listMock, updateMock } = vi.hoisted(() => ({
  listMock: vi.fn(),
  updateMock: vi.fn(),
}));

vi.mock("@plane/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/services/workflow-settings.service", () => ({
  WorkflowSettingsService: class {
    list = listMock;
    update = updateMock;
  },
}));

import { WorkflowSettingsList } from "./workflow-settings-list";

const items = [
  { key: "state_rollup", configurable: true, value: { enabled: true }, source: "default" },
  { key: "auto_close", configurable: true, value: 0, source: "instance" },
  { key: "blocked_gate", configurable: false, value: true, source: "default" },
];

describe("WorkflowSettingsList", () => {
  beforeEach(() => {
    listMock.mockReset();
    updateMock.mockReset();
    listMock.mockResolvedValue(items);
  });

  it("lists every automation with the source of its value", async () => {
    render(<WorkflowSettingsList workspaceSlug="acme" />);

    await waitFor(() =>
      expect(screen.getByLabelText("workspace_settings.settings.workflow.rollup_label")).toBeTruthy()
    );
    expect(screen.getByLabelText("workspace_settings.settings.workflow.auto_close_label")).toBeTruthy();
    expect(screen.getByText("workspace_settings.settings.workflow.blocked_label")).toBeTruthy();
    expect(screen.getByText("workspace_settings.settings.workflow.source_instance")).toBeTruthy();
  });

  it("shows blocking as always on, with no input", async () => {
    render(<WorkflowSettingsList workspaceSlug="acme" />);

    await waitFor(() => expect(screen.getByText("workspace_settings.settings.workflow.always_on")).toBeTruthy());
    expect(screen.queryByRole("checkbox", { name: /blocked/i })).toBeNull();
  });

  it("does not send a month value outside 0 to 12", async () => {
    render(<WorkflowSettingsList workspaceSlug="acme" />);
    const input = (await screen.findByLabelText(
      "workspace_settings.settings.workflow.auto_close_label"
    )) as HTMLInputElement;

    input.value = "13";
    fireEvent.blur(input);

    expect(updateMock).not.toHaveBeenCalled();
    expect(input.value).toBe("0");
  });

  it("saves a valid month value", async () => {
    updateMock.mockResolvedValue({ key: "auto_close", configurable: true, value: 6, source: "workspace" });
    render(<WorkflowSettingsList workspaceSlug="acme" />);
    const input = (await screen.findByLabelText(
      "workspace_settings.settings.workflow.auto_close_label"
    )) as HTMLInputElement;

    input.value = "6";
    fireEvent.blur(input);

    await waitFor(() => expect(updateMock).toHaveBeenCalledWith("acme", "auto_close", 6));
  });
});
