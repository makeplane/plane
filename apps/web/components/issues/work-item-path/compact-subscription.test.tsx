/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { IssueSubscription } from "@/components/issues/issue-detail/subscription";

const removeSubscription = vi.hoisted(() => vi.fn().mockResolvedValue(undefined));

vi.mock("@plane/i18n", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/store/use-issue-detail", () => ({
  useIssueDetail: () => ({
    subscription: { getSubscriptionByIssueId: () => true },
    createSubscription: vi.fn(),
    removeSubscription,
  }),
}));
vi.mock("@/hooks/store/user", () => ({ useUserPermissions: () => ({ allowPermissions: () => true }) }));

afterEach(cleanup);

describe("IssueSubscription in a narrow header", () => {
  it("has an icon form, so the current crumb keeps its room", () => {
    render(<IssueSubscription workspaceSlug="acme" projectId="p1" issueId="i1" />);

    const compact = screen
      .getAllByRole("button", { name: "common.actions.unsubscribe" })
      .filter((button) => !button.textContent);
    expect(compact).toHaveLength(1);

    fireEvent.click(compact[0]);
    expect(removeSubscription).toHaveBeenCalledWith("acme", "p1", "i1");
  });
});
