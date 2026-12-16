/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import type { ComponentProps } from "react";
import { IssueRelationsSelect } from "./relations-select";
import type { TPendingIssueRelation } from "../relations";

const picker = vi.hoisted(() => ({ props: null as Record<string, any> | null }));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/components/relations", () => ({
  useTimeLineRelationOptions: () => ({
    blocked_by: { key: "blocked_by", i18n_label: "Blocked by", icon: () => null },
    relates_to: { key: "relates_to", i18n_label: "Relates to", icon: () => null },
  }),
}));
vi.mock("@/components/core/modals/existing-issues-list-modal", () => ({
  ExistingIssuesListModal: (props: Record<string, any>) => {
    picker.props = props;
    return <div data-testid="existing-issues-picker" />;
  },
}));

afterEach(() => {
  cleanup();
  picker.props = null;
});

beforeAll(() => {
  // jsdom does not implement the animation API used by Base UI's scroll area.
  // oxlint-disable-next-line no-extend-native
  Object.defineProperty(Element.prototype, "getAnimations", { configurable: true, value: () => [] });
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    }
  );
});

const selectedIssue = { id: "ops", name: "Deploy", project__identifier: "OPS", sequence_id: 12 };

function Select({ value: initialValue = [], ...props }: Partial<ComponentProps<typeof IssueRelationsSelect>> = {}) {
  const [value, setValue] = useState<TPendingIssueRelation[]>(initialValue);
  return (
    <IssueRelationsSelect workspaceSlug="workspace" projectId="platform" value={value} onChange={setValue} {...props} />
  );
}

describe("create work item relations picker", () => {
  it("opens the existing search with workspace-level selection enabled", async () => {
    render(<Select />);
    fireEvent.click(screen.getByRole("button", { name: "common.relations" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Blocked by" }));
    await screen.findByTestId("existing-issues-picker");
    expect(picker.props).toMatchObject({
      workspaceSlug: "workspace",
      projectId: "platform",
      workspaceLevelToggle: true,
      searchParams: { issue_relation: true },
    });
    await act(() => picker.props!.handleOnSubmit([selectedIssue]));
    await waitFor(() => expect(screen.getByText("Blocked by: OPS-12")).toBeTruthy());
    expect(picker.props!.shouldHideIssue(selectedIssue)).toBe(true);
  });

  it("shows cross-project identifiers and allows removing selected relations", () => {
    render(<Select value={[{ relationType: "blocked_by", issue: selectedIssue }]} />);
    expect(screen.getByTitle("Deploy").textContent).toContain("OPS-12");
    fireEvent.click(screen.getByRole("button", { name: "common.remove Blocked by: OPS-12" }));
    expect(screen.queryByTitle("Deploy")).toBeNull();
  });

  it("disables selection and removal while submitting", () => {
    render(<Select disabled value={[{ relationType: "blocked_by", issue: selectedIssue }]} />);
    expect(screen.getByRole("button", { name: "common.relations" }).hasAttribute("disabled")).toBe(true);
    expect(screen.getByRole("button", { name: "common.remove Blocked by: OPS-12" }).hasAttribute("disabled")).toBe(
      true
    );
  });
});
