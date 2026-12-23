/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { listMock, setMock } = vi.hoisted(() => ({
  listMock: vi.fn(),
  setMock: vi.fn(),
}));

vi.mock("@plane/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/services/workflow-rules.service", () => ({
  WorkflowRulesService: class {
    list = listMock;
    set = setMock;
  },
}));

import { WorkflowRulesList } from "./workflow-rules-list";

describe("WorkflowRulesList", () => {
  beforeEach(() => {
    listMock.mockReset();
    setMock.mockReset();
    listMock.mockResolvedValue([{ id: "r1", name: "Late for a day", is_on: true }]);
  });

  it("switches a rule off for the workspace", async () => {
    setMock.mockResolvedValue({ id: "r1", name: "Late for a day", is_on: false });
    render(<WorkflowRulesList workspaceSlug="acme" />);
    const box = (await screen.findByLabelText("Late for a day")) as HTMLInputElement;
    expect(box.checked).toBe(true);

    fireEvent.click(box);

    await waitFor(() => expect(box.checked).toBe(false));
    expect(setMock).toHaveBeenCalledWith("acme", "r1", false);
  });

  it("keeps the old state and says so when saving fails", async () => {
    setMock.mockRejectedValue({ error: "no" });
    render(<WorkflowRulesList workspaceSlug="acme" />);
    const box = (await screen.findByLabelText("Late for a day")) as HTMLInputElement;

    fireEvent.click(box);

    await screen.findByText("workspace_settings.settings.workflow.save_error");
    expect(box.checked).toBe(true);
  });

  it("says when no rule is active", async () => {
    listMock.mockResolvedValue([]);
    render(<WorkflowRulesList workspaceSlug="acme" />);

    expect(await screen.findByText("workspace_settings.settings.workflow.rules_empty")).toBeTruthy();
  });

  it.each([
    [{ code: "feature_not_in_plan" }, "workspace_settings.settings.workflow.rules_not_in_plan"],
    [{ error: "boom" }, "workspace_settings.settings.workflow.rules_load_error"],
  ])("explains why nothing is listed (%o)", async (failure, message) => {
    listMock.mockRejectedValue(failure);
    render(<WorkflowRulesList workspaceSlug="acme" />);

    expect(await screen.findByText(message)).toBeTruthy();
  });
});
