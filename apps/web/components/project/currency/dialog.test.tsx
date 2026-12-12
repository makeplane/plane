/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { IProject } from "@plane/types";

const store = vi.hoisted(() => ({
  updateProject: vi.fn(() => Promise.resolve()),
  getProjectEstimates: vi.fn(() => Promise.resolve()),
}));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@plane/blocks/toast", () => ({ setToast: vi.fn() }));
vi.mock("@/hooks/store/use-project", () => ({ useProject: () => ({ updateProject: store.updateProject }) }));
vi.mock("@/hooks/store/estimates", () => ({
  useProjectEstimates: () => ({ getProjectEstimates: store.getProjectEstimates }),
}));

import { ProjectCurrencyDialog } from "./dialog";

const project = { id: "p1", name: "Apollo", currency: "IRR" } as unknown as IProject;
const save = () => screen.getByRole("button", { name: "project_settings.currency.save" }) as HTMLButtonElement;

describe("ProjectCurrencyDialog", () => {
  beforeEach(() => {
    store.updateProject.mockClear();
    store.getProjectEstimates.mockClear();
  });

  it("has nothing to save until another currency is chosen", () => {
    render(<ProjectCurrencyDialog workspaceSlug="acme" project={project} onClose={vi.fn()} />);

    expect(save().disabled).toBe(true);
    expect(screen.queryByText("project_settings.currency.relabel_warning")).toBeNull();
  });

  it("warns that amounts are not converted, saves and reloads the attributes", async () => {
    const onClose = vi.fn();
    render(<ProjectCurrencyDialog workspaceSlug="acme" project={project} initialCurrency="USD" onClose={onClose} />);

    expect(screen.getByText("project_settings.currency.relabel_warning")).toBeTruthy();
    fireEvent.click(save());

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(store.updateProject).toHaveBeenCalledWith("acme", "p1", { currency: "USD" });
    expect(store.getProjectEstimates).toHaveBeenCalledWith("acme", "p1");
  });

  it("stays open when the change is refused", async () => {
    store.updateProject.mockRejectedValueOnce(new Error("refused"));
    const onClose = vi.fn();
    render(<ProjectCurrencyDialog workspaceSlug="acme" project={project} initialCurrency="USD" onClose={onClose} />);

    fireEvent.click(save());

    await waitFor(() => expect(save().disabled).toBe(false));
    expect(onClose).not.toHaveBeenCalled();
  });
});
